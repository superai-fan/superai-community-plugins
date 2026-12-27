"""Service Catalog to SLO & Alert Coverage Mapper (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-alert-slo-mapper"

TIER_WEIGHTS = {
    "tier0": 4,
    "tier1": 3,
    "tier2": 2,
    "tier3": 1,
}

REQUIRED_BURN_TIERS = {
    "tier0": ("fast", "slow", "ticket"),
    "tier1": ("fast", "slow"),
    "tier2": ("ticket",),
    "tier3": (),
}

VALID_SEVERITIES = ("page", "warn", "ticket")


def _norm_tier(raw: str | None) -> str:
    value = str(raw or "tier2").strip().lower().replace("-", "").replace("_", "")
    if value in ("p0", "critical", "t0"):
        return "tier0"
    if value in ("p1", "high", "t1"):
        return "tier1"
    if value in ("p2", "medium", "t2"):
        return "tier2"
    if value in ("p3", "low", "t3"):
        return "tier3"
    if value in TIER_WEIGHTS:
        return value
    raise ValueError(f"Unsupported service tier: {raw}")


def _validate_services(services: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(services, list) or not services:
        raise ValueError("services must be a non-empty list.")
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for idx, entry in enumerate(services):
        if not isinstance(entry, dict):
            raise ValueError(f"Service entry {idx} must be an object.")
        sid = str(entry.get("id", "")).strip()
        if not sid:
            raise ValueError(f"Service entry {idx} missing id.")
        if sid in seen:
            raise ValueError(f"Duplicate service id: {sid}")
        seen.add(sid)
        owner = str(entry.get("owner", "")).strip()
        tier = _norm_tier(entry.get("tier"))
        result.append(
            {
                "id": sid,
                "name": str(entry.get("name", sid)).strip() or sid,
                "tier": tier,
                "owner": owner,
                "runbook_url": str(entry.get("runbook_url", "")).strip(),
            }
        )
    return result


def _validate_slos(slos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(slos, list):
        raise ValueError("slos must be a list.")
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for idx, entry in enumerate(slos):
        if not isinstance(entry, dict):
            raise ValueError(f"SLO entry {idx} must be an object.")
        slo_id = str(entry.get("id", "")).strip()
        service_id = str(entry.get("service_id", "")).strip()
        if not slo_id or not service_id:
            raise ValueError(f"SLO entry {idx} must include id and service_id.")
        if slo_id in seen:
            raise ValueError(f"Duplicate SLO id: {slo_id}")
        seen.add(slo_id)
        target = float(entry.get("target_pct", 99.9))
        if target <= 0.0 or target >= 100.0:
            raise ValueError(f"SLO '{slo_id}' target_pct must be between 0 and 100 exclusive.")
        result.append(
            {
                "id": slo_id,
                "service_id": service_id,
                "sli": str(entry.get("sli", "availability")).strip().lower(),
                "target_pct": target,
                "window_days": int(entry.get("window_days", 30)),
            }
        )
    return result


def _validate_alerts(alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list.")
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for idx, entry in enumerate(alerts):
        if not isinstance(entry, dict):
            raise ValueError(f"Alert entry {idx} must be an object.")
        aid = str(entry.get("id", "")).strip()
        service_id = str(entry.get("service_id", "")).strip()
        if not aid:
            raise ValueError(f"Alert entry {idx} missing id.")
        if aid in seen:
            raise ValueError(f"Duplicate alert id: {aid}")
        seen.add(aid)
        severity = str(entry.get("severity", "ticket")).strip().lower()
        if severity not in VALID_SEVERITIES:
            raise ValueError(f"Alert '{aid}' has invalid severity '{severity}'.")
        burn_tier = str(entry.get("burn_tier", "")).strip().lower()
        result.append(
            {
                "id": aid,
                "service_id": service_id,
                "slo_id": str(entry.get("slo_id", "")).strip(),
                "severity": severity,
                "burn_tier": burn_tier,
                "channel": str(entry.get("channel", "")).strip(),
            }
        )
    return result


def map_service_coverage(
    services: list[dict[str, Any]],
    slos: list[dict[str, Any]],
    alerts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Cross-map services, SLOs, and alerts to detect coverage and orphan issues."""
    svc_list = _validate_services(services)
    slo_list = _validate_slos(slos)
    alert_list = _validate_alerts(alerts)

    svc_ids = {s["id"] for s in svc_list}
    slo_ids = {o["id"] for o in slo_list}
    slos_by_svc: dict[str, list[dict[str, Any]]] = {s["id"]: [] for s in svc_list}
    alerts_by_svc: dict[str, list[dict[str, Any]]] = {s["id"]: [] for s in svc_list}

    orphan_slos: list[dict[str, Any]] = []
    for slo in slo_list:
        if slo["service_id"] in slos_by_svc:
            slos_by_svc[slo["service_id"]].append(slo)
        else:
            orphan_slos.append({"id": slo["id"], "service_id": slo["service_id"]})

    orphan_alerts: list[dict[str, Any]] = []
    dangling_slo_alerts: list[dict[str, Any]] = []
    for alert in alert_list:
        if alert["service_id"] not in svc_ids:
            orphan_alerts.append(
                {"id": alert["id"], "service_id": alert["service_id"], "reason": "unknown_service"}
            )
            continue
        alerts_by_svc[alert["service_id"]].append(alert)
        if alert["slo_id"] and alert["slo_id"] not in slo_ids:
            dangling_slo_alerts.append(
                {"id": alert["id"], "service_id": alert["service_id"], "slo_id": alert["slo_id"]}
            )

    rows: list[dict[str, Any]] = []
    unmonitored_critical: list[str] = []
    fully_covered = 0

    for svc in svc_list:
        sid = svc["id"]
        svc_slos = slos_by_svc[sid]
        svc_alerts = alerts_by_svc[sid]
        has_owner = bool(svc["owner"])
        has_slo = len(svc_slos) > 0
        has_alert = len(svc_alerts) > 0
        has_page = any(a["severity"] == "page" for a in svc_alerts)

        if has_slo and has_alert and has_owner and (svc["tier"] not in ("tier0", "tier1") or has_page):
            status = "covered"
            fully_covered += 1
        elif not has_slo and not has_alert:
            status = "unmonitored"
        else:
            status = "partial"

        if svc["tier"] in ("tier0", "tier1") and (not has_slo or not has_alert or not has_page):
            unmonitored_critical.append(sid)

        rows.append(
            {
                "service_id": sid,
                "name": svc["name"],
                "tier": svc["tier"],
                "owner": svc["owner"],
                "slo_count": len(svc_slos),
                "alert_count": len(svc_alerts),
                "has_page_alert": has_page,
                "has_owner": has_owner,
                "has_runbook": bool(svc["runbook_url"]),
                "status": status,
            }
        )

    coverage_pct = round((fully_covered / len(svc_list)) * 100.0, 2)
    return {
        "total_services": len(svc_list),
        "fully_covered_services": fully_covered,
        "coverage_pct": coverage_pct,
        "unmonitored_critical": unmonitored_critical,
        "orphan_slos": orphan_slos,
        "orphan_alerts": orphan_alerts,
        "dangling_slo_alerts": dangling_slo_alerts,
        "services": rows,
    }


def audit_burn_rate_tiers(
    services: list[dict[str, Any]],
    slos: list[dict[str, Any]],
    alerts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Audit each SLO for required fast/slow/ticket burn-rate alert coverage."""
    svc_list = _validate_services(services)
    slo_list = _validate_slos(slos)
    alert_list = _validate_alerts(alerts)
    svc_map = {s["id"]: s for s in svc_list}

    alerts_by_slo: dict[str, list[dict[str, Any]]] = {o["id"]: [] for o in slo_list}
    for alert in alert_list:
        if alert["slo_id"] in alerts_by_slo:
            alerts_by_slo[alert["slo_id"]].append(alert)

    findings: list[dict[str, Any]] = []
    compliant = 0
    for slo in slo_list:
        svc = svc_map.get(slo["service_id"])
        tier = svc["tier"] if svc else "tier2"
        required = REQUIRED_BURN_TIERS[tier]
        present = sorted(
            {a["burn_tier"] for a in alerts_by_slo[slo["id"]] if a["burn_tier"]}
        )
        missing = [t for t in required if t not in present]
        is_ok = len(missing) == 0
        if is_ok:
            compliant += 1
        findings.append(
            {
                "slo_id": slo["id"],
                "service_id": slo["service_id"],
                "tier": tier,
                "sli": slo["sli"],
                "target_pct": slo["target_pct"],
                "required_burn_tiers": list(required),
                "present_burn_tiers": present,
                "missing_burn_tiers": missing,
                "compliant": is_ok,
            }
        )

    score = round((compliant / len(slo_list)) * 100.0, 2) if slo_list else 100.0
    return {
        "total_slos": len(slo_list),
        "compliant_slos": compliant,
        "burn_rate_compliance_pct": score,
        "findings": findings,
    }


def prioritize_coverage_gaps(
    services: list[dict[str, Any]],
    slos: list[dict[str, Any]],
    alerts: list[dict[str, Any]],
    top_n: int = 10,
) -> dict[str, Any]:
    """Rank service, SLO, and alert remediation items by risk score."""
    if top_n <= 0:
        raise ValueError("top_n must be positive.")
    coverage = map_service_coverage(services, slos, alerts)
    burn = audit_burn_rate_tiers(services, slos, alerts)

    gaps: list[dict[str, Any]] = []
    for row in coverage["services"]:
        weight = TIER_WEIGHTS[row["tier"]]
        if row["slo_count"] == 0:
            gaps.append(
                {
                    "type": "missing_slo",
                    "service_id": row["service_id"],
                    "tier": row["tier"],
                    "risk_score": weight * 25,
                    "detail": f"Service '{row['service_id']}' ({row['tier']}) has no SLO target.",
                }
            )
        if row["alert_count"] == 0:
            gaps.append(
                {
                    "type": "missing_alert",
                    "service_id": row["service_id"],
                    "tier": row["tier"],
                    "risk_score": weight * 22,
                    "detail": f"Service '{row['service_id']}' ({row['tier']}) has no alert rule.",
                }
            )
        elif row["tier"] in ("tier0", "tier1") and not row["has_page_alert"]:
            gaps.append(
                {
                    "type": "missing_page_alert",
                    "service_id": row["service_id"],
                    "tier": row["tier"],
                    "risk_score": weight * 18,
                    "detail": f"Critical service '{row['service_id']}' lacks a paging alert.",
                }
            )
        if not row["has_owner"]:
            gaps.append(
                {
                    "type": "missing_owner",
                    "service_id": row["service_id"],
                    "tier": row["tier"],
                    "risk_score": weight * 12,
                    "detail": f"Service '{row['service_id']}' has no assigned on-call owner.",
                }
            )
        if row["tier"] in ("tier0", "tier1") and not row["has_runbook"]:
            gaps.append(
                {
                    "type": "missing_runbook",
                    "service_id": row["service_id"],
                    "tier": row["tier"],
                    "risk_score": weight * 8,
                    "detail": f"Critical service '{row['service_id']}' has no runbook URL.",
                }
            )

    for finding in burn["findings"]:
        if finding["missing_burn_tiers"]:
            weight = TIER_WEIGHTS[finding["tier"]]
            missing_txt = ", ".join(finding["missing_burn_tiers"])
            gaps.append(
                {
                    "type": "missing_burn_rate_tier",
                    "service_id": finding["service_id"],
                    "slo_id": finding["slo_id"],
                    "tier": finding["tier"],
                    "risk_score": weight * 10 + len(finding["missing_burn_tiers"]) * 5,
                    "detail": f"SLO '{finding['slo_id']}' missing burn-rate tier(s): {missing_txt}.",
                }
            )

    for orphan in coverage["orphan_alerts"]:
        gaps.append(
            {
                "type": "orphan_alert",
                "service_id": orphan["service_id"],
                "alert_id": orphan["id"],
                "tier": "unknown",
                "risk_score": 15,
                "detail": f"Alert '{orphan['id']}' targets unknown service '{orphan['service_id']}'.",
            }
        )

    gaps.sort(key=lambda item: (-item["risk_score"], item["type"], item["service_id"]))
    return {
        "total_gaps": len(gaps),
        "top_gaps": gaps[:top_n],
        "coverage_pct": coverage["coverage_pct"],
        "burn_rate_compliance_pct": burn["burn_rate_compliance_pct"],
    }


def render_coverage_report(
    services: list[dict[str, Any]],
    slos: list[dict[str, Any]],
    alerts: list[dict[str, Any]],
    title: str = "SLO & Alert Coverage Audit",
    top_n: int = 8,
) -> dict[str, Any]:
    """Render a Markdown audit matrix and top remediation backlog."""
    coverage = map_service_coverage(services, slos, alerts)
    burn = audit_burn_rate_tiers(services, slos, alerts)
    priority = prioritize_coverage_gaps(services, slos, alerts, top_n=top_n)

    lines = [
        f"# {title}",
        "",
        f"- **Services**: {coverage['fully_covered_services']}/{coverage['total_services']} covered ({coverage['coverage_pct']}%)",
        f"- **Burn-Rate Compliance**: {burn['compliant_slos']}/{burn['total_slos']} SLOs ({burn['burn_rate_compliance_pct']}%)",
        f"- **Orphan Alerts**: {len(coverage['orphan_alerts'])}",
        f"- **Unmonitored Critical**: {', '.join(coverage['unmonitored_critical']) or 'none'}",
        "",
        "## Service Matrix",
        "",
        "| Service | Tier | Owner | SLOs | Alerts | Page | Status |",
        "| --- | --- | --- | ---: | ---: | --- | --- |",
    ]
    for row in coverage["services"]:
        owner = row["owner"] or "MISSING"
        page = "yes" if row["has_page_alert"] else "no"
        lines.append(
            f"| {row['service_id']} | {row['tier']} | {owner} | {row['slo_count']} | {row['alert_count']} | {page} | {row['status']} |"
        )

    lines.extend(["", "## Top Remediation Gaps", ""])
    if not priority["top_gaps"]:
        lines.append("- No coverage gaps detected.")
    else:
        for gap in priority["top_gaps"]:
            lines.append(f"- **[{gap['risk_score']}] {gap['type']}**: {gap['detail']}")

    return {
        "title": title,
        "coverage_pct": coverage["coverage_pct"],
        "burn_rate_compliance_pct": burn["burn_rate_compliance_pct"],
        "total_gaps": priority["total_gaps"],
        "markdown": "\n".join(lines),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "map_service_coverage",
        "description": "Cross-map service catalogs, SLO targets, and alert rules to flag unmonitored services and orphan alerts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "services": {"type": "array", "items": {"type": "object"}},
                "slos": {"type": "array", "items": {"type": "object"}},
                "alerts": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["services", "slos", "alerts"],
        },
    },
    {
        "name": "audit_burn_rate_tiers",
        "description": "Verify each SLO defines the required fast, slow, and ticket burn-rate alert tiers for its service tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "services": {"type": "array", "items": {"type": "object"}},
                "slos": {"type": "array", "items": {"type": "object"}},
                "alerts": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["services", "slos", "alerts"],
        },
    },
    {
        "name": "prioritize_coverage_gaps",
        "description": "Rank missing SLOs, missing alerts, burn-rate tier gaps, and orphan rules by service criticality.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "services": {"type": "array", "items": {"type": "object"}},
                "slos": {"type": "array", "items": {"type": "object"}},
                "alerts": {"type": "array", "items": {"type": "object"}},
                "top_n": {"type": "integer", "default": 10},
            },
            "required": ["services", "slos", "alerts"],
        },
    },
    {
        "name": "render_coverage_report",
        "description": "Render a Markdown SLO and alert coverage matrix with prioritized remediation actions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "services": {"type": "array", "items": {"type": "object"}},
                "slos": {"type": "array", "items": {"type": "object"}},
                "alerts": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "SLO & Alert Coverage Audit"},
                "top_n": {"type": "integer", "default": 8},
            },
            "required": ["services", "slos", "alerts"],
        },
    },
]

TOOL_HANDLERS = {
    "map_service_coverage": map_service_coverage,
    "audit_burn_rate_tiers": audit_burn_rate_tiers,
    "prioritize_coverage_gaps": prioritize_coverage_gaps,
    "render_coverage_report": render_coverage_report,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Service Catalog to SLO & Alert Coverage CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
