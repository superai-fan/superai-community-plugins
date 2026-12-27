"""Alert-to-Runbook Link & Coverage Auditor (superai-alert-playbook-map).

Pure Python 3.12 standard-library module cross-checking alert rule registries
against runbook catalogs to detect missing/broken links, stale docs, owner
mismatches, orphan runbooks, and severity coverage gaps.
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import sys
from typing import Any

PLUGIN_ID = "superai-alert-playbook-map"
HIGH_SEVERITIES = frozenset({"SEV1", "SEV2", "CRITICAL", "HIGH", "PAGE"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_alert_runbooks",
        "description": "Audit alert rules against a runbook catalog for missing links, broken refs, bad URL schemes, and stale reviews.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "runbooks": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string", "default": "2026-06-30"},
                "max_stale_days": {"type": "integer", "minimum": 1, "default": 180},
            },
            "required": ["alerts", "runbooks"],
        },
    },
    {
        "name": "find_orphan_runbooks",
        "description": "Identify runbooks in the catalog that are not referenced by any alert rule.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "runbooks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["alerts", "runbooks"],
        },
    },
    {
        "name": "check_owner_hygiene",
        "description": "Detect missing owners and owner mismatches between alert rules and their linked runbooks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "runbooks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["alerts", "runbooks"],
        },
    },
    {
        "name": "build_coverage_report",
        "description": "Compute overall and severity-grouped runbook coverage metrics and render a Markdown audit report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "runbooks": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string", "default": "2026-06-30"},
                "max_stale_days": {"type": "integer", "minimum": 1, "default": 180},
            },
            "required": ["alerts", "runbooks"],
        },
    },
]


def _parse_date(raw: str, field_name: str = "date") -> date:
    text = str(raw or "").strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date for {field_name}: {raw!r}; expected YYYY-MM-DD") from exc


def _norm_url(url: str) -> str:
    return str(url or "").strip().rstrip("/")


def _index_runbooks(runbooks: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(runbooks, list):
        raise ValueError("runbooks must be a list")
    catalog: dict[str, dict[str, Any]] = {}
    for idx, rb in enumerate(runbooks):
        if not isinstance(rb, dict):
            raise ValueError(f"runbooks[{idx}] must be an object")
        url = _norm_url(rb.get("url", ""))
        if not url:
            raise ValueError(f"runbooks[{idx}].url must be non-empty")
        catalog[url] = rb
    return catalog


def audit_alert_runbooks(
    alerts: list[dict[str, Any]],
    runbooks: list[dict[str, Any]],
    as_of_date: str = "2026-06-30",
    max_stale_days: int = 180,
) -> dict[str, Any]:
    """Cross-check alert rules against runbook catalog for gaps and staleness."""
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list")
    stale_cap = int(max_stale_days)
    if stale_cap < 1:
        raise ValueError("max_stale_days must be >= 1")
    as_of = _parse_date(as_of_date, "as_of_date")
    catalog = _index_runbooks(runbooks)

    issues: list[dict[str, Any]] = []
    covered = 0
    high_sev_missing = 0

    for idx, alert in enumerate(alerts):
        if not isinstance(alert, dict):
            raise ValueError(f"alerts[{idx}] must be an object")
        rule = str(alert.get("rule", f"rule-{idx + 1}")).strip()
        sev = str(alert.get("severity", "SEV3")).strip().upper()
        url = _norm_url(alert.get("runbook_url", ""))

        if not url:
            if sev in HIGH_SEVERITIES:
                high_sev_missing += 1
            issues.append({"rule": rule, "severity": sev, "code": "missing_link", "detail": "no runbook_url configured"})
            continue

        if not (url.lower().startswith("https://") or url.lower().startswith("http://")):
            issues.append({"rule": rule, "severity": sev, "code": "unsafe_scheme", "detail": f"invalid URL scheme: {url}"})
            continue

        rb = catalog.get(url)
        if rb is None:
            if sev in HIGH_SEVERITIES:
                high_sev_missing += 1
            issues.append({"rule": rule, "severity": sev, "code": "broken_link", "detail": f"runbook not found in catalog: {url}"})
            continue

        covered += 1
        reviewed_raw = str(rb.get("last_reviewed", "")).strip()
        if reviewed_raw:
            rev_dt = _parse_date(reviewed_raw, f"runbook[{url}].last_reviewed")
            age_days = (as_of - rev_dt).days
            if age_days > stale_cap:
                issues.append(
                    {
                        "rule": rule,
                        "severity": sev,
                        "code": "stale_runbook",
                        "detail": f"last reviewed {age_days} days ago (> {stale_cap})",
                    }
                )
        else:
            issues.append({"rule": rule, "severity": sev, "code": "missing_review_date", "detail": f"no last_reviewed on {url}"})

    total = len(alerts)
    cov_pct = round((covered / total * 100.0) if total else 100.0, 2)
    return {
        "total_alerts": total,
        "covered_alerts": covered,
        "coverage_pct": cov_pct,
        "high_severity_gaps": high_sev_missing,
        "issue_count": len(issues),
        "issues": issues,
    }


def find_orphan_runbooks(
    alerts: list[dict[str, Any]],
    runbooks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Identify catalog runbooks not referenced by any alert rule."""
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list")
    catalog = _index_runbooks(runbooks)
    referenced = {_norm_url(a.get("runbook_url", "")) for a in alerts if isinstance(a, dict) and a.get("runbook_url")}

    orphans = [
        {"url": url, "title": str(rb.get("title", url)), "owner": str(rb.get("owner", "")).strip()}
        for url, rb in sorted(catalog.items())
        if url not in referenced
    ]
    return {
        "catalog_count": len(catalog),
        "referenced_count": len(catalog) - len(orphans),
        "orphan_count": len(orphans),
        "orphans": orphans,
    }


def check_owner_hygiene(
    alerts: list[dict[str, Any]],
    runbooks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Flag missing owners and owner mismatches between alerts and runbooks."""
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list")
    catalog = _index_runbooks(runbooks)

    mismatches: list[dict[str, str]] = []
    missing_owners: list[str] = []

    for idx, alert in enumerate(alerts):
        if not isinstance(alert, dict):
            raise ValueError(f"alerts[{idx}] must be an object")
        rule = str(alert.get("rule", f"rule-{idx + 1}")).strip()
        a_owner = str(alert.get("owner", "")).strip().lower()
        url = _norm_url(alert.get("runbook_url", ""))
        if not a_owner:
            missing_owners.append(f"alert:{rule}")
        rb = catalog.get(url)
        if rb is not None:
            r_owner = str(rb.get("owner", "")).strip().lower()
            if not r_owner:
                missing_owners.append(f"runbook:{url}")
            elif a_owner and r_owner and a_owner != r_owner:
                mismatches.append({"rule": rule, "alert_owner": a_owner, "runbook_owner": r_owner, "runbook_url": url})

    return {
        "missing_owner_count": len(missing_owners),
        "mismatch_count": len(mismatches),
        "missing_owners": missing_owners,
        "mismatches": mismatches,
    }


def build_coverage_report(
    alerts: list[dict[str, Any]],
    runbooks: list[dict[str, Any]],
    as_of_date: str = "2026-06-30",
    max_stale_days: int = 180,
) -> dict[str, Any]:
    """Generate overall and per-severity coverage metrics and Markdown report."""
    audit = audit_alert_runbooks(alerts, runbooks, as_of_date=as_of_date, max_stale_days=max_stale_days)
    orphans = find_orphan_runbooks(alerts, runbooks)
    owners = check_owner_hygiene(alerts, runbooks)
    catalog = _index_runbooks(runbooks)

    by_sev: dict[str, dict[str, int]] = {}
    for alert in alerts:
        sev = str(alert.get("severity", "SEV3")).strip().upper()
        url = _norm_url(alert.get("runbook_url", ""))
        row = by_sev.setdefault(sev, {"total": 0, "covered": 0})
        row["total"] += 1
        if url and url in catalog:
            row["covered"] += 1

    md = [
        f"# Alert-to-Runbook Coverage Report ({as_of_date})",
        "",
        f"- **Alert Coverage**: {audit['covered_alerts']}/{audit['total_alerts']} ({audit['coverage_pct']}%)",
        f"- **High-Severity Gaps**: {audit['high_severity_gaps']}",
        f"- **Orphan Runbooks**: {orphans['orphan_count']}",
        f"- **Owner Mismatches**: {owners['mismatch_count']}",
        "",
        "## Coverage by Severity",
        "| Severity | Covered | Total | Coverage |",
        "| --- | --- | --- | --- |",
    ]
    for sev, row in sorted(by_sev.items()):
        pct = round(row["covered"] / max(1, row["total"]) * 100.0, 1)
        md.append(f"| {sev} | {row['covered']} | {row['total']} | {pct}% |")

    if audit["issues"]:
        md.extend(["", "## Issues", "| Rule | Severity | Code | Detail |", "| --- | --- | --- | --- |"])
        for iss in audit["issues"]:
            md.append(f"| {iss['rule']} | {iss['severity']} | `{iss['code']}` | {iss['detail']} |")

    return {
        "coverage_pct": audit["coverage_pct"],
        "high_severity_gaps": audit["high_severity_gaps"],
        "orphan_count": orphans["orphan_count"],
        "owner_mismatch_count": owners["mismatch_count"],
        "by_severity": by_sev,
        "markdown_report": "\n".join(md),
    }


TOOL_HANDLERS = {
    "audit_alert_runbooks": audit_alert_runbooks,
    "find_orphan_runbooks": find_orphan_runbooks,
    "check_owner_hygiene": check_owner_hygiene,
    "build_coverage_report": build_coverage_report,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Alert-to-Runbook Link & Coverage Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
