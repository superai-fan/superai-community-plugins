"""Offline CCPA/CPRA California privacy-rights and GPC compliance mapper."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ccpa-cpra-mapper"

AD_SHARE_TAGS = {"ad_retargeting", "cross_context_ads", "data_broker_pixel", "third_party_profile", "social_pixel"}
SPI_CATEGORIES = {
    "ssn", "drivers_license", "financial_account", "precise_geolocation",
    "racial_ethnic_origin", "religious_belief", "health_data", "biometric", "genetic",
}
REQUIRED_NOTICE_FIELDS = ("categories_collected", "business_purposes", "retention_periods", "sells_or_shares", "opt_out_url")
REQUIRED_VENDOR_CLAUSES = ("no_selling_or_sharing", "purpose_limitation", "no_cross_combine", "compliance_notice", "audit_right")

CPRA_WEIGHTS = {
    "notice_at_collection": 15,
    "gpc_honored": 20,
    "opt_out_link": 15,
    "spi_limit_link": 10,
    "dsr_workflow": 15,
    "vendor_addenda": 10,
    "retention_schedule": 8,
    "annual_risk_assessment": 7,
}

TOOL_SPEC = [
    {
        "name": "evaluate_gpc_handling",
        "description": "Evaluate whether a site properly suppresses sale/sharing tags when Sec-GPC: 1 is present.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sec_gpc": {"type": "string"},
                "tags_fired": {"type": "array", "items": {"type": "string"}},
                "sale_share_enabled": {"type": "boolean"},
                "user_acknowledged": {"type": "boolean"},
            },
            "required": ["sec_gpc"],
        },
    },
    {
        "name": "audit_notice_at_collection",
        "description": "Audit a Notice at Collection metadata dict for required CPRA disclosures.",
        "input_schema": {
            "type": "object",
            "properties": {
                "notice": {"type": "object"},
            },
            "required": ["notice"],
        },
    },
    {
        "name": "check_spi_controls",
        "description": "Check sensitive personal information (SPI) data flows for purpose limits and opt-out gates.",
        "input_schema": {
            "type": "object",
            "properties": {
                "data_elements": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["data_elements"],
        },
    },
    {
        "name": "audit_vendor_contracts",
        "description": "Validate mandatory CPRA service-provider/contractor restriction clauses.",
        "input_schema": {
            "type": "object",
            "properties": {
                "vendors": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["vendors"],
        },
    },
    {
        "name": "score_cpra_readiness",
        "description": "Compute a weighted 0-100 CCPA/CPRA readiness score and missing-control backlog.",
        "input_schema": {
            "type": "object",
            "properties": {
                "controls": {"type": "object"},
            },
            "required": ["controls"],
        },
    },
]


def evaluate_gpc_handling(args: dict[str, Any]) -> dict[str, Any]:
    gpc_val = str(args.get("sec_gpc") or "").strip()
    gpc_active = gpc_val == "1"
    fired = [str(t).strip().lower() for t in (args.get("tags_fired") or []) if str(t).strip()]
    sale_on = bool(args.get("sale_share_enabled", False))
    acked = bool(args.get("user_acknowledged", False))

    violations: list[str] = []
    leaked_tags = sorted(set(fired) & AD_SHARE_TAGS) if gpc_active else []
    if gpc_active:
        if sale_on:
            violations.append("sale_share_enabled remained true despite Sec-GPC: 1.")
        if leaked_tags:
            violations.append(f"Cross-context ad/share tag(s) fired under GPC: {', '.join(leaked_tags)}.")
        if not acked:
            violations.append("Recommend visibly acknowledging honored GPC preference to user.")

    compliant = not (gpc_active and (sale_on or leaked_tags))
    return {
        "gpc_active": gpc_active,
        "compliant": compliant,
        "leaked_tags": leaked_tags,
        "user_acknowledged": acked,
        "issues": violations,
    }


def audit_notice_at_collection(args: dict[str, Any]) -> dict[str, Any]:
    notice = args.get("notice")
    if not isinstance(notice, dict):
        raise ValueError("'notice' must be a JSON object.")

    missing = []
    for field in REQUIRED_NOTICE_FIELDS:
        val = notice.get(field)
        if val is None or val == "" or val == [] or val == {}:
            missing.append(field)

    issues = [f"Missing required Notice at Collection element: '{f}'." for f in missing]
    if notice.get("sells_or_shares") is True and not notice.get("opt_out_url"):
        issues.append("Businesses that sell/share PI must provide a 'Do Not Sell or Share' link.")
    if notice.get("collects_spi") is True and not notice.get("limit_spi_url"):
        issues.append("Collecting non-exempt SPI requires a 'Limit the Use of My SPI' link.")

    return {
        "missing_fields": missing,
        "compliant": len(missing) == 0 and len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
    }


def check_spi_controls(args: dict[str, Any]) -> dict[str, Any]:
    elements = args.get("data_elements")
    if not isinstance(elements, list):
        raise ValueError("'data_elements' must be a list of objects.")

    findings = []
    spi_count = 0
    for idx, el in enumerate(elements):
        if not isinstance(el, dict):
            continue
        cat = str(el.get("category") or "").strip().lower()
        name = str(el.get("name") or f"field-{idx + 1}")
        if cat not in SPI_CATEGORIES:
            continue
        spi_count += 1
        if not el.get("purpose_limited", False):
            findings.append({"field": name, "category": cat, "code": "SPI_UNLIMITED_PURPOSE", "severity": "high", "message": "SPI lacks strict purpose limitation or Limit-SPI control."})
        if el.get("used_for_ads", False):
            findings.append({"field": name, "category": cat, "code": "SPI_AD_TARGETING", "severity": "critical", "message": "SPI must not be used for cross-context ads without opt-out."})
        if not el.get("encrypted", False):
            findings.append({"field": name, "category": cat, "code": "SPI_UNENCRYPTED", "severity": "high", "message": "SPI should be encrypted at rest and in transit."})

    return {
        "spi_element_count": spi_count,
        "finding_count": len(findings),
        "compliant": len(findings) == 0,
        "findings": findings,
    }


def audit_vendor_contracts(args: dict[str, Any]) -> dict[str, Any]:
    vendors = args.get("vendors")
    if not isinstance(vendors, list):
        raise ValueError("'vendors' must be a list of objects.")

    findings = []
    for idx, v in enumerate(vendors):
        if not isinstance(v, dict):
            continue
        name = str(v.get("name") or f"vendor-{idx + 1}")
        clauses = {str(c).strip().lower() for c in (v.get("clauses") or [])}
        missing = [c for c in REQUIRED_VENDOR_CLAUSES if c not in clauses]
        if missing:
            findings.append({"vendor": name, "missing_clauses": missing, "severity": "high"})

    return {
        "vendor_count": len(vendors),
        "non_compliant_count": len(findings),
        "compliant": len(findings) == 0,
        "findings": findings,
    }


def score_cpra_readiness(args: dict[str, Any]) -> dict[str, Any]:
    controls = args.get("controls")
    if not isinstance(controls, dict):
        raise ValueError("'controls' must be a JSON object.")
    total = sum(CPRA_WEIGHTS.values())
    earned = 0
    missing = []
    for k, w in CPRA_WEIGHTS.items():
        if controls.get(k, False):
            earned += w
        else:
            missing.append({"control": k, "weight": w})
    score = round((earned / total) * 100.0, 2) if total else 0.0
    grade = "A" if score >= 90 else "B" if score >= 80 else "C" if score >= 65 else "D" if score >= 50 else "F"
    return {
        "score": score,
        "grade": grade,
        "ready": score >= 85.0,
        "missing_controls": sorted(missing, key=lambda m: -m["weight"]),
    }


_HANDLERS = {
    "evaluate_gpc_handling": evaluate_gpc_handling,
    "audit_notice_at_collection": audit_notice_at_collection,
    "check_spi_controls": check_spi_controls,
    "audit_vendor_contracts": audit_vendor_contracts,
    "score_cpra_readiness": score_cpra_readiness,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CCPA/CPRA privacy-rights and GPC mapper CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
