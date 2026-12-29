"""Offline VEX evaluator and SBOM reachability triage plugin."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-sbom-vuln-triage"

VALID_STATUSES = (
    "affected",
    "not_affected",
    "fixed",
    "under_investigation",
)

VALID_JUSTIFICATIONS = (
    "component_not_present",
    "vulnerable_code_not_present",
    "vulnerable_code_not_in_execute_path",
    "vulnerable_code_cannot_be_controlled_by_adversary",
    "inline_mitigations_already_exist",
)

STATUS_PRIORITY = {
    "fixed": 4,
    "not_affected": 3,
    "affected": 2,
    "under_investigation": 1,
}

SEVERITY_WEIGHTS = {
    "critical": 10.0,
    "high": 7.5,
    "medium": 4.0,
    "low": 1.5,
    "info": 0.5,
    "unknown": 3.0,
}

DEFAULT_SLA_DAYS = {
    "critical": 7,
    "high": 15,
    "medium": 45,
    "low": 90,
    "info": 180,
    "unknown": 60,
}

TOOL_SPEC = [
    {
        "name": "evaluate_vex_statements",
        "description": "Validate and deterministically resolve VEX statements keyed by (vuln_id, purl).",
        "input_schema": {
            "type": "object",
            "properties": {
                "statements": {"type": "array", "items": {"type": "object"}},
                "prefer_stricter_on_tie": {"type": "boolean"},
            },
            "required": ["statements"],
        },
    },
    {
        "name": "triage_sbom_advisories",
        "description": "Merge SBOM components, advisories, VEX statements, and reachability to suppress non-actionable findings.",
        "input_schema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
                "advisories": {"type": "array", "items": {"type": "object"}},
                "vex_statements": {"type": "array", "items": {"type": "object"}},
                "reachability": {"type": "array", "items": {"type": "object"}},
                "suppress_unreachable": {"type": "boolean"},
            },
            "required": ["advisories"],
        },
    },
    {
        "name": "check_reachability_suppression",
        "description": "Evaluate whether advisory affected symbols are reachable from declared entry points.",
        "input_schema": {
            "type": "object",
            "properties": {
                "advisories": {"type": "array", "items": {"type": "object"}},
                "reachable_symbols": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["advisories", "reachable_symbols"],
        },
    },
    {
        "name": "compute_sla_exposure",
        "description": "Compute SLA age, deadline, breach status, and compliance rate for active triaged advisories.",
        "input_schema": {
            "type": "object",
            "properties": {
                "findings": {"type": "array", "items": {"type": "object"}},
                "sla_days": {"type": "object"},
                "as_of": {"type": "string"},
            },
            "required": ["findings"],
        },
    },
    {
        "name": "generate_vex_template",
        "description": "Generate an OpenVEX-style JSON document template from advisory findings and defaults.",
        "input_schema": {
            "type": "object",
            "properties": {
                "findings": {"type": "array", "items": {"type": "object"}},
                "author": {"type": "string"},
                "role": {"type": "string"},
                "default_status": {"type": "string"},
                "timestamp": {"type": "string"},
            },
            "required": ["findings"],
        },
    },
]


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        try:
            d = date.fromisoformat(value.strip()[:10])
            return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
        except ValueError:
            return None


def _normalize_severity(raw: Any) -> str:
    text = str(raw or "unknown").strip().lower()
    if text in SEVERITY_WEIGHTS:
        return text
    if text in ("moderate", "med"):
        return "medium"
    if text in ("crit", "severe"):
        return "critical"
    return "unknown"


def _normalize_purl(raw: Any) -> str:
    text = str(raw or "").strip()
    return text.lower()


def _normalize_vuln_id(raw: Any) -> str:
    return str(raw or "").strip().upper()


def _canonical_symbol(entry: str) -> str:
    return str(entry or "").strip().lower()


def _validate_statement(stmt: dict[str, Any], index: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    issues: list[dict[str, Any]] = []
    vuln_id = _normalize_vuln_id(stmt.get("vuln_id") or stmt.get("vulnerability"))
    purl = _normalize_purl(stmt.get("purl") or stmt.get("product"))
    status = str(stmt.get("status") or "").strip().lower()
    justification = str(stmt.get("justification") or "").strip().lower()
    impact_statement = str(stmt.get("impact_statement") or "").strip()
    action_statement = str(stmt.get("action_statement") or "").strip()
    raw_ts = str(stmt.get("timestamp") or stmt.get("last_updated") or "").strip()
    parsed_ts = _parse_iso_datetime(raw_ts)

    if not vuln_id:
        issues.append({"index": index, "code": "MISSING_VULN_ID", "severity": "error", "message": "Missing vuln_id."})
    if not purl:
        issues.append({"index": index, "code": "MISSING_PURL", "severity": "error", "message": "Missing purl."})
    if status not in VALID_STATUSES:
        issues.append(
            {
                "index": index,
                "code": "INVALID_STATUS",
                "severity": "error",
                "message": f"Invalid status '{status}'. Expected one of {list(VALID_STATUSES)}.",
            }
        )
    if status == "not_affected":
        if justification not in VALID_JUSTIFICATIONS:
            issues.append(
                {
                    "index": index,
                    "code": "MISSING_JUSTIFICATION",
                    "severity": "warning",
                    "message": "not_affected statement should include a valid VEX justification.",
                }
            )
        if not impact_statement and justification not in VALID_JUSTIFICATIONS:
            issues.append(
                {
                    "index": index,
                    "code": "MISSING_IMPACT_STATEMENT",
                    "severity": "warning",
                    "message": "Provide impact_statement when justification is omitted or custom.",
                }
            )
    if status == "affected" and not action_statement:
        issues.append(
            {
                "index": index,
                "code": "MISSING_ACTION_STATEMENT",
                "severity": "warning",
                "message": "affected statement should include an action_statement describing remediation.",
            }
        )
    if raw_ts and parsed_ts is None:
        issues.append(
            {
                "index": index,
                "code": "INVALID_TIMESTAMP",
                "severity": "warning",
                "message": f"Unable to parse timestamp '{raw_ts}'.",
            }
        )

    normalized = {
        "vuln_id": vuln_id,
        "purl": purl,
        "status": status,
        "justification": justification if justification else None,
        "impact_statement": impact_statement if impact_statement else None,
        "action_statement": action_statement if action_statement else None,
        "timestamp": parsed_ts.isoformat() if parsed_ts else None,
        "source": str(stmt.get("source") or "local-vex").strip(),
        "_ts_epoch": parsed_ts.timestamp() if parsed_ts else 0.0,
        "_index": index,
    }
    return normalized, issues


def _statement_rank(stmt: dict[str, Any], prefer_stricter: bool) -> tuple[float, int, int]:
    status = stmt["status"]
    if prefer_stricter:
        stricter_map = {"affected": 4, "under_investigation": 3, "not_affected": 2, "fixed": 1}
        status_score = stricter_map.get(status, 0)
    else:
        status_score = STATUS_PRIORITY.get(status, 0)
    return (float(stmt["_ts_epoch"]), status_score, int(stmt["_index"]))


def evaluate_vex_statements(args: dict[str, Any]) -> dict[str, Any]:
    statements = args.get("statements")
    if not isinstance(statements, list):
        raise ValueError("'statements' must be a list of objects.")
    prefer_stricter = bool(args.get("prefer_stricter_on_tie", True))

    all_issues: list[dict[str, Any]] = []
    resolved_map: dict[tuple[str, str], dict[str, Any]] = {}
    conflicts: list[dict[str, Any]] = []
    rejected_count = 0

    for idx, raw in enumerate(statements):
        if not isinstance(raw, dict):
            all_issues.append({"index": idx, "code": "INVALID_ENTRY", "severity": "error", "message": "Statement must be an object."})
            rejected_count += 1
            continue
        norm, issues = _validate_statement(raw, idx)
        all_issues.extend(issues)
        has_error = any(i["severity"] == "error" for i in issues)
        if has_error:
            rejected_count += 1
            continue

        key = (norm["vuln_id"], norm["purl"])
        existing = resolved_map.get(key)
        if existing is None:
            resolved_map[key] = norm
            continue

        if existing["status"] != norm["status"]:
            conflicts.append(
                {
                    "vuln_id": key[0],
                    "purl": key[1],
                    "previous_status": existing["status"],
                    "incoming_status": norm["status"],
                    "previous_timestamp": existing["timestamp"],
                    "incoming_timestamp": norm["timestamp"],
                }
            )
        if _statement_rank(norm, prefer_stricter) >= _statement_rank(existing, prefer_stricter):
            resolved_map[key] = norm

    resolved = []
    status_counts = {s: 0 for s in VALID_STATUSES}
    for key in sorted(resolved_map.keys()):
        item = {k: v for k, v in resolved_map[key].items() if not k.startswith("_")}
        resolved.append(item)
        status_counts[item["status"]] = status_counts.get(item["status"], 0) + 1

    error_count = sum(1 for i in all_issues if i["severity"] == "error")
    warning_count = sum(1 for i in all_issues if i["severity"] == "warning")

    return {
        "input_count": len(statements),
        "resolved_count": len(resolved),
        "rejected_count": rejected_count,
        "conflict_count": len(conflicts),
        "error_count": error_count,
        "warning_count": warning_count,
        "status_counts": status_counts,
        "conflicts": conflicts,
        "issues": all_issues,
        "resolved_statements": resolved,
        "valid": error_count == 0,
    }


def check_reachability_suppression(args: dict[str, Any]) -> dict[str, Any]:
    advisories = args.get("advisories")
    reachable_entries = args.get("reachable_symbols")
    if not isinstance(advisories, list) or not isinstance(reachable_entries, list):
        raise ValueError("'advisories' and 'reachable_symbols' must be lists.")

    reachable_by_purl: dict[str, set[str]] = {}
    reachable_global: set[str] = set()
    for entry in reachable_entries:
        if not isinstance(entry, dict):
            continue
        purl = _normalize_purl(entry.get("purl"))
        symbols = entry.get("symbols")
        if isinstance(symbols, list):
            for sym in symbols:
                csym = _canonical_symbol(sym)
                if not csym:
                    continue
                if purl:
                    reachable_by_purl.setdefault(purl, set()).add(csym)
                else:
                    reachable_global.add(csym)
        single = entry.get("symbol")
        if single:
            csym = _canonical_symbol(single)
            if purl:
                reachable_by_purl.setdefault(purl, set()).add(csym)
            else:
                reachable_global.add(csym)

    results: list[dict[str, Any]] = []
    counts = {"reachable": 0, "unreachable": 0, "unknown": 0}
    for adv in advisories:
        if not isinstance(adv, dict):
            continue
        vuln_id = _normalize_vuln_id(adv.get("vuln_id"))
        purl = _normalize_purl(adv.get("purl"))
        affected_symbols = [_canonical_symbol(s) for s in (adv.get("affected_symbols") or []) if _canonical_symbol(s)]

        if not affected_symbols:
            status = "unknown"
            matched: list[str] = []
            reason = "No affected symbols specified on advisory."
        elif purl not in reachable_by_purl and not reachable_global:
            status = "unknown"
            matched = []
            reason = "No call-graph coverage available for component."
        else:
            pkg_syms = reachable_by_purl.get(purl, set()) | reachable_global
            matched = sorted(set(affected_symbols) & pkg_syms)
            if matched:
                status = "reachable"
                reason = f"Matched reachable symbol(s): {', '.join(matched)}."
            else:
                status = "unreachable"
                reason = "Component has reachability coverage, but no affected symbols are reached."

        counts[status] += 1
        results.append(
            {
                "vuln_id": vuln_id,
                "purl": purl,
                "reachability_status": status,
                "matched_symbols": matched,
                "suppressed_candidate": status == "unreachable",
                "reason": reason,
            }
        )

    total = len(results)
    noise_reduction = round(counts["unreachable"] / total, 4) if total else 0.0
    return {
        "total_advisories": total,
        "counts": counts,
        "noise_reduction_ratio": noise_reduction,
        "evaluations": results,
    }


def _resolve_triage_decision(
    adv: dict[str, Any],
    component_present: bool,
    vex_entry: dict[str, Any] | None,
    reach_status: str,
    suppress_unreachable: bool,
) -> tuple[str, str, str]:
    if not component_present:
        return ("suppressed", "component_not_present", "Component purl not present in supplied SBOM.")
    if vex_entry is not None:
        vstatus = vex_entry["status"]
        if vstatus == "fixed":
            return ("suppressed", "vex_fixed", "Resolved as fixed by VEX statement.")
        if vstatus == "not_affected":
            just = vex_entry.get("justification") or "not_affected"
            return ("suppressed", f"vex_not_affected:{just}", "Suppressed by VEX not_affected statement.")
        if vstatus == "under_investigation":
            return ("monitor", "vex_under_investigation", "Flagged under_investigation in VEX.")
        if vstatus == "affected":
            return ("actionable", "vex_affected", "Confirmed affected by VEX statement.")
    if suppress_unreachable and reach_status == "unreachable":
        return ("suppressed", "code_unreachable", "Affected symbols are unreachable from declared entry points.")
    if reach_status == "reachable":
        return ("actionable", "code_reachable", "Affected symbol confirmed reachable from entry points.")
    return ("actionable", "default_conservative", "No suppression evidence; retained for remediation.")


def triage_sbom_advisories(args: dict[str, Any]) -> dict[str, Any]:
    advisories = args.get("advisories")
    if not isinstance(advisories, list):
        raise ValueError("'advisories' must be a list of objects.")
    components = args.get("components")
    vex_raw = args.get("vex_statements") or []
    reach_raw = args.get("reachability") or []
    suppress_unreachable = bool(args.get("suppress_unreachable", True))

    sbom_purls: set[str] | None = None
    if isinstance(components, list) and len(components) > 0:
        sbom_purls = {_normalize_purl(c.get("purl")) for c in components if isinstance(c, dict) and c.get("purl")}

    vex_map: dict[tuple[str, str], dict[str, Any]] = {}
    if isinstance(vex_raw, list) and vex_raw:
        vex_eval = evaluate_vex_statements({"statements": vex_raw, "prefer_stricter_on_tie": True})
        for stmt in vex_eval["resolved_statements"]:
            vex_map[(stmt["vuln_id"], stmt["purl"])] = stmt

    reach_map: dict[tuple[str, str], str] = {}
    if isinstance(reach_raw, list):
        for r in reach_raw:
            if not isinstance(r, dict):
                continue
            key = (_normalize_vuln_id(r.get("vuln_id")), _normalize_purl(r.get("purl")))
            status = str(r.get("status") or r.get("reachability_status") or "unknown").strip().lower()
            if status in ("reachable", "unreachable", "unknown"):
                reach_map[key] = status

    triaged: list[dict[str, Any]] = []
    bucket_counts = {"actionable": 0, "monitor": 0, "suppressed": 0}
    raw_risk = 0.0
    residual_risk = 0.0

    for adv in advisories:
        if not isinstance(adv, dict):
            continue
        vuln_id = _normalize_vuln_id(adv.get("vuln_id"))
        purl = _normalize_purl(adv.get("purl"))
        severity = _normalize_severity(adv.get("severity"))
        weight = SEVERITY_WEIGHTS[severity]
        cvss = adv.get("cvss")
        score = float(cvss) if isinstance(cvss, (int, float)) and 0.0 <= float(cvss) <= 10.0 else weight
        raw_risk += score

        present = True if sbom_purls is None else (purl in sbom_purls)
        vex_entry = vex_map.get((vuln_id, purl))
        reach_status = reach_map.get((vuln_id, purl), "unknown")

        bucket, reason_code, explanation = _resolve_triage_decision(
            adv, present, vex_entry, reach_status, suppress_unreachable
        )
        bucket_counts[bucket] += 1
        if bucket == "actionable":
            residual_risk += score
        elif bucket == "monitor":
            residual_risk += score * 0.5

        triaged.append(
            {
                "vuln_id": vuln_id,
                "purl": purl,
                "severity": severity,
                "score": round(score, 2),
                "published_at": adv.get("published_at"),
                "vex_status": vex_entry["status"] if vex_entry else None,
                "reachability_status": reach_status,
                "triage_status": bucket,
                "reason_code": reason_code,
                "explanation": explanation,
            }
        )

    triaged.sort(key=lambda item: ({"actionable": 0, "monitor": 1, "suppressed": 2}[item["triage_status"]], -item["score"], item["vuln_id"]))
    reduction_pct = round(((raw_risk - residual_risk) / raw_risk) * 100.0, 2) if raw_risk > 0 else 0.0

    return {
        "total_advisories": len(triaged),
        "bucket_counts": bucket_counts,
        "raw_risk_score": round(raw_risk, 2),
        "residual_risk_score": round(residual_risk, 2),
        "risk_reduction_pct": reduction_pct,
        "actionable": [t for t in triaged if t["triage_status"] == "actionable"],
        "monitor": [t for t in triaged if t["triage_status"] == "monitor"],
        "suppressed": [t for t in triaged if t["triage_status"] == "suppressed"],
    }


def compute_sla_exposure(args: dict[str, Any]) -> dict[str, Any]:
    findings = args.get("findings")
    if not isinstance(findings, list):
        raise ValueError("'findings' must be a list of objects.")

    sla_cfg = dict(DEFAULT_SLA_DAYS)
    custom_sla = args.get("sla_days")
    if isinstance(custom_sla, dict):
        for k, v in custom_sla.items():
            sev = _normalize_severity(k)
            if isinstance(v, (int, float)) and v >= 0:
                sla_cfg[sev] = int(v)

    as_of_dt = _parse_iso_datetime(args.get("as_of")) if args.get("as_of") else None
    if as_of_dt is None:
        as_of_date = date(2026, 1, 1) if args.get("as_of") is None else None
        if as_of_date is None:
            raise ValueError("Invalid 'as_of' ISO date string.")
    else:
        as_of_date = as_of_dt.date()

    items: list[dict[str, Any]] = []
    breached_count = 0
    due_soon_count = 0
    active_count = 0
    skipped_suppressed = 0
    max_overdue_days = 0

    for f in findings:
        if not isinstance(f, dict):
            continue
        tstatus = str(f.get("triage_status") or "actionable").strip().lower()
        if tstatus == "suppressed":
            skipped_suppressed += 1
            continue
        active_count += 1
        sev = _normalize_severity(f.get("severity"))
        window_days = sla_cfg.get(sev, sla_cfg["unknown"])
        pub_dt = _parse_iso_datetime(f.get("published_at") or f.get("detected_at"))
        if pub_dt is None:
            items.append(
                {
                    "vuln_id": _normalize_vuln_id(f.get("vuln_id")),
                    "purl": _normalize_purl(f.get("purl")),
                    "severity": sev,
                    "sla_status": "unknown_date",
                    "sla_window_days": window_days,
                }
            )
            continue

        pub_date = pub_dt.date()
        deadline = pub_date + timedelta(days=window_days)
        age_days = (as_of_date - pub_date).days
        remaining_days = (deadline - as_of_date).days
        if remaining_days < 0:
            sla_status = "breached"
            breached_count += 1
            max_overdue_days = max(max_overdue_days, abs(remaining_days))
        elif remaining_days <= 3:
            sla_status = "due_soon"
            due_soon_count += 1
        else:
            sla_status = "on_track"

        items.append(
            {
                "vuln_id": _normalize_vuln_id(f.get("vuln_id")),
                "purl": _normalize_purl(f.get("purl")),
                "severity": sev,
                "published_at": pub_date.isoformat(),
                "deadline": deadline.isoformat(),
                "age_days": age_days,
                "remaining_days": remaining_days,
                "sla_window_days": window_days,
                "sla_status": sla_status,
            }
        )

    items.sort(key=lambda x: (0 if x["sla_status"] == "breached" else 1 if x["sla_status"] == "due_soon" else 2, x.get("remaining_days", 9999)))
    compliance_rate = round(((active_count - breached_count) / active_count) * 100.0, 2) if active_count > 0 else 100.0

    return {
        "as_of": as_of_date.isoformat(),
        "active_count": active_count,
        "skipped_suppressed": skipped_suppressed,
        "breached_count": breached_count,
        "due_soon_count": due_soon_count,
        "max_overdue_days": max_overdue_days,
        "sla_compliance_pct": compliance_rate,
        "sla_policy_days": sla_cfg,
        "items": items,
    }


def generate_vex_template(args: dict[str, Any]) -> dict[str, Any]:
    findings = args.get("findings")
    if not isinstance(findings, list):
        raise ValueError("'findings' must be a list of objects.")

    author = str(args.get("author") or "security-team@example.org").strip()
    role = str(args.get("role") or "Document Creator").strip()
    default_status = str(args.get("default_status") or "under_investigation").strip().lower()
    if default_status not in VALID_STATUSES:
        raise ValueError(f"Invalid default_status '{default_status}'.")

    ts_dt = _parse_iso_datetime(args.get("timestamp")) if args.get("timestamp") else datetime(2026, 1, 1, tzinfo=timezone.utc)
    if ts_dt is None:
        raise ValueError("Invalid 'timestamp' ISO string.")
    ts_str = ts_dt.isoformat().replace("+00:00", "Z")

    statements: list[dict[str, Any]] = []
    for f in findings:
        if not isinstance(f, dict):
            continue
        vuln_id = _normalize_vuln_id(f.get("vuln_id"))
        purl = _normalize_purl(f.get("purl"))
        if not vuln_id or not purl:
            continue
        status = str(f.get("status") or default_status).strip().lower()
        if status not in VALID_STATUSES:
            status = default_status
        stmt: dict[str, Any] = {
            "vulnerability": {"name": vuln_id},
            "products": [{"@id": purl}],
            "status": status,
            "timestamp": ts_str,
        }
        if status == "not_affected":
            just = str(f.get("justification") or "vulnerable_code_not_in_execute_path").strip().lower()
            stmt["justification"] = just if just in VALID_JUSTIFICATIONS else "vulnerable_code_not_in_execute_path"
            stmt["impact_statement"] = str(f.get("impact_statement") or "Pending verification of non-reachability.")
        elif status == "affected":
            stmt["action_statement"] = str(f.get("action_statement") or "Upgrade component to a patched version.")
        statements.append(stmt)

    digest = hashlib.sha256(
        json.dumps({"author": author, "timestamp": ts_str, "statements": statements}, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]

    return {
        "@context": "https://example.org/openvex/v0.2.0",
        "@id": f"https://example.org/vex/{digest}",
        "author": author,
        "role": role,
        "timestamp": ts_str,
        "version": 1,
        "statement_count": len(statements),
        "statements": statements,
    }


_HANDLERS = {
    "evaluate_vex_statements": evaluate_vex_statements,
    "triage_sbom_advisories": triage_sbom_advisories,
    "check_reachability_suppression": check_reachability_suppression,
    "compute_sla_exposure": compute_sla_exposure,
    "generate_vex_template": generate_vex_template,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SBOM vulnerability triage and VEX evaluator CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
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
