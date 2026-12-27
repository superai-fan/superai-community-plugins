"""Mobile Client Version & Deprecation Matrix - stdlib only.

Maps active mobile client SemVer versions to backend API deprecation and sunset
schedules, evaluates upgrade gates, quantifies forced-upgrade blast radius,
and builds phased bilingual sunset notices.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, timedelta
from typing import Any

PLUGIN_ID = "superai-api-version-sunset"

_SEMVER_PATTERN = r"^v?(\d+)\.(\d+)\.(\d+)$"
_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_client_version",
        "description": "Evaluate a mobile client SemVer against min_supported and recommended versions and emit RFC 8594 Sunset headers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_version": {"type": "string", "description": "Client SemVer (e.g. 1.9.4)."},
                "min_supported": {"type": "string", "description": "Minimum supported SemVer before force_upgrade."},
                "recommended": {"type": "string", "description": "Latest recommended SemVer."},
                "sunset_date": {"type": "string", "description": "Optional YYYY-MM-DD sunset date."},
                "deprecation_date": {"type": "string", "description": "Optional YYYY-MM-DD deprecation date."},
                "today": {"type": "string", "description": "Optional YYYY-MM-DD current date for deterministic checks."},
            },
            "required": ["client_version", "min_supported", "recommended"],
        },
    },
    {
        "name": "calculate_sunset_blast_radius",
        "description": "Calculate active users impacted by raising min_supported or retiring an API version.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cohorts": {"type": "array", "description": "List of {version, active_users, api_version} cohorts."},
                "new_min_supported": {"type": "string", "description": "Proposed minimum supported SemVer."},
                "safe_threshold_pct": {"type": "number", "description": "Maximum recommended forced-upgrade percent (default 5.0)."},
            },
            "required": ["cohorts", "new_min_supported"],
        },
    },
    {
        "name": "audit_compatibility_matrix",
        "description": "Audit API-to-client version deprecation entries for date order, overlaps, and past-sunset active traffic.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "description": "List of {api_version, min_client, max_client, deprecated_on, sunset_on, daily_calls} dicts."},
                "today": {"type": "string", "description": "Optional YYYY-MM-DD reference date (default 2026-06-15)."},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "build_sunset_notice_plan",
        "description": "Generate a phased bilingual EN/ZH deprecation notice timeline leading up to a sunset date.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "api_version": {"type": "string", "description": "API version label (e.g. v1)."},
                "sunset_date": {"type": "string", "description": "Target sunset date YYYY-MM-DD."},
                "min_upgrade_version": {"type": "string", "description": "Required target client SemVer."},
                "migration_url": {"type": "string", "description": "RFC 2606 docs link (default https://app.example.com/docs/upgrade)."},
            },
            "required": ["api_version", "sunset_date", "min_upgrade_version"],
        },
    },
]


def _parse_semver(text: str) -> tuple[int, int, int]:
    m = re.match(_SEMVER_PATTERN, str(text or "").strip())
    if not m:
        raise ValueError(f"Invalid SemVer '{text}' (expected MAJOR.MINOR.PATCH)")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _parse_date(text: str) -> date:
    return date.fromisoformat(str(text).strip())


def evaluate_client_version(
    client_version: str,
    min_supported: str,
    recommended: str,
    sunset_date: str | None = None,
    deprecation_date: str | None = None,
    today: str | None = None,
) -> dict[str, Any]:
    """Classify a mobile client SemVer and return upgrade action + RFC 8594 headers."""
    cv = _parse_semver(client_version)
    mv = _parse_semver(min_supported)
    rv = _parse_semver(recommended)
    if mv > rv:
        raise ValueError("min_supported must be <= recommended")

    ref_day = _parse_date(today) if today else date.fromisoformat("2026-06-15")
    headers: dict[str, str] = {}
    days_until_sunset: int | None = None

    if deprecation_date:
        dep_d = _parse_date(deprecation_date)
        headers["Deprecation"] = dep_d.isoformat()
    if sunset_date:
        sun_d = _parse_date(sunset_date)
        days_until_sunset = (sun_d - ref_day).days
        headers["Sunset"] = sun_d.strftime("%a, %d %b %Y 00:00:00 GMT")

    if cv < mv:
        action = "force_upgrade"
        reason = f"Client {client_version} is below minimum supported version {min_supported}."
    elif cv < rv:
        action = "soft_nudge"
        reason = f"Client {client_version} is supported but older than recommended {recommended}."
    else:
        action = "ok"
        reason = "Client is up to date."

    if action == "soft_nudge" and days_until_sunset is not None and days_until_sunset <= 0:
        action = "force_upgrade"
        reason = f"Sunset date {sunset_date} has passed for older version {client_version}."

    return {
        "client_version": client_version,
        "action": action,
        "blocked": action == "force_upgrade",
        "reason": reason,
        "days_until_sunset": days_until_sunset,
        "recommended_headers": headers,
    }


def calculate_sunset_blast_radius(
    cohorts: list[dict[str, Any]],
    new_min_supported: str,
    safe_threshold_pct: float = 5.0,
) -> dict[str, Any]:
    """Compute users forced to upgrade when raising min_supported."""
    if not isinstance(cohorts, list) or not cohorts:
        raise ValueError("cohorts must be a non-empty list")
    new_min = _parse_semver(new_min_supported)
    threshold = max(0.1, min(100.0, float(safe_threshold_pct)))

    total_users = 0
    impacted_users = 0
    impacted_cohorts: list[dict[str, Any]] = []
    safe_cohorts: list[dict[str, Any]] = []

    for c in cohorts:
        if not isinstance(c, dict):
            continue
        ver_str = str(c.get("version") or "").strip()
        ver = _parse_semver(ver_str)
        users = max(0, int(c.get("active_users", 0)))
        total_users += users
        row = {"version": ver_str, "active_users": users, "api_version": str(c.get("api_version") or "")}
        if ver < new_min:
            impacted_users += users
            impacted_cohorts.append(row)
        else:
            safe_cohorts.append(row)

    impacted_pct = round((impacted_users / total_users) * 100.0, 2) if total_users else 0.0
    is_safe = impacted_pct <= threshold
    return {
        "safe_to_enforce": is_safe,
        "new_min_supported": new_min_supported,
        "total_active_users": total_users,
        "impacted_users": impacted_users,
        "impacted_pct": impacted_pct,
        "safe_threshold_pct": threshold,
        "impacted_cohorts": sorted(impacted_cohorts, key=lambda x: -x["active_users"]),
        "safe_cohort_count": len(safe_cohorts),
        "recommendation": (
            f"Safe to raise min_supported to {new_min_supported} ({impacted_pct}% impacted <= {threshold}%)."
            if is_safe
            else f"Hold hard block: {impacted_pct}% of users impacted (> {threshold}%); run soft_nudge campaign first."
        ),
    }


def audit_compatibility_matrix(
    entries: list[dict[str, Any]],
    today: str = "2026-06-15",
) -> dict[str, Any]:
    """Audit API-to-client version deprecation matrix for schedule and traffic risks."""
    if not isinstance(entries, list) or not entries:
        return {"passed": False, "entry_count": 0, "findings": [{"rule_id": "AVS-000", "severity": "HIGH", "message": "entries must be a non-empty list."}]}

    ref_day = _parse_date(today)
    findings: list[dict[str, str]] = []
    seen_apis: set[str] = set()

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            findings.append({"rule_id": "AVS-001", "severity": "HIGH", "message": f"entries[{idx}] must be an object."})
            continue
        api_ver = str(entry.get("api_version") or "").strip()
        if not api_ver:
            findings.append({"rule_id": "AVS-002", "severity": "HIGH", "message": f"entries[{idx}] omits api_version."})
            continue
        if api_ver in seen_apis:
            findings.append({"rule_id": "AVS-003", "severity": "HIGH", "message": f"Duplicate api_version '{api_ver}' in matrix."})
        seen_apis.add(api_ver)

        if entry.get("min_client") and entry.get("max_client"):
            min_c = _parse_semver(entry["min_client"])
            max_c = _parse_semver(entry["max_client"])
            if min_c > max_c:
                findings.append({"rule_id": "AVS-004", "severity": "HIGH", "message": f"{api_ver}: min_client > max_client."})

        dep_s = entry.get("deprecated_on")
        sun_s = entry.get("sunset_on")
        daily = int(entry.get("daily_calls", 0))
        if dep_s and sun_s:
            dep_d = _parse_date(dep_s)
            sun_d = _parse_date(sun_s)
            if sun_d < dep_d:
                findings.append({"rule_id": "AVS-005", "severity": "HIGH", "message": f"{api_ver}: sunset_on precedes deprecated_on."})
            elif (sun_d - dep_d).days < 30:
                findings.append({"rule_id": "AVS-006", "severity": "MEDIUM", "message": f"{api_ver}: deprecation notice window ({(sun_d - dep_d).days}d) is shorter than 30 days."})
            if sun_d < ref_day and daily > 0:
                findings.append({"rule_id": "AVS-007", "severity": "HIGH", "message": f"{api_ver}: past sunset date ({sun_s}) yet still receiving {daily} daily call(s)."})
            elif 0 <= (sun_d - ref_day).days <= 14 and daily > 1000:
                findings.append({"rule_id": "AVS-008", "severity": "MEDIUM", "message": f"{api_ver}: sunset in {(sun_d - ref_day).days}d with {daily} daily calls active."})

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_sev = 0
    for f in findings:
        counts[f["severity"]] += 1
        max_sev = max(max_sev, _SEVERITY_RANK[f["severity"]])

    return {
        "passed": max_sev < _SEVERITY_RANK["HIGH"],
        "entry_count": len(entries),
        "counts": counts,
        "findings": findings,
    }


def build_sunset_notice_plan(
    api_version: str,
    sunset_date: str,
    min_upgrade_version: str,
    migration_url: str = "https://app.example.com/docs/upgrade",
) -> dict[str, Any]:
    """Generate a phased bilingual EN/ZH deprecation notice timeline."""
    _parse_semver(min_upgrade_version)
    sun_d = _parse_date(sunset_date)
    milestones = [
        (60, "announcement", "In-app banner + email digest"),
        (30, "soft_nudge", "Modal prompt on cold start"),
        (14, "urgent_nudge", "Dismissible warning on every session"),
        (7, "grace_final", "Daily countdown prompt + support link"),
        (0, "sunset", "Force-upgrade gate enabled"),
    ]
    plan: list[dict[str, Any]] = []
    for days_before, phase, channel in milestones:
        send_d = sun_d - timedelta(days=days_before)
        plan.append(
            {
                "date": send_d.isoformat(),
                "days_before_sunset": days_before,
                "phase": phase,
                "channel": channel,
                "message_en": f"API {api_version} retires on {sun_d.isoformat()}. Please update to {min_upgrade_version}+ ({migration_url}).",
                "message_zh": f"API {api_version} 将于 {sun_d.isoformat()} 下线，请升级至 {min_upgrade_version}+（详情：{migration_url}）。",
            }
        )
    return {
        "api_version": api_version,
        "sunset_date": sun_d.isoformat(),
        "min_upgrade_version": min_upgrade_version,
        "migration_url": migration_url,
        "milestones": plan,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "evaluate_client_version":
        return evaluate_client_version(
            client_version=args["client_version"],
            min_supported=args["min_supported"],
            recommended=args["recommended"],
            sunset_date=args.get("sunset_date"),
            deprecation_date=args.get("deprecation_date"),
            today=args.get("today"),
        )
    if name == "calculate_sunset_blast_radius":
        return calculate_sunset_blast_radius(
            cohorts=args["cohorts"],
            new_min_supported=args["new_min_supported"],
            safe_threshold_pct=args.get("safe_threshold_pct", 5.0),
        )
    if name == "audit_compatibility_matrix":
        return audit_compatibility_matrix(
            entries=args["entries"],
            today=args.get("today", "2026-06-15"),
        )
    if name == "build_sunset_notice_plan":
        return build_sunset_notice_plan(
            api_version=args["api_version"],
            sunset_date=args["sunset_date"],
            min_upgrade_version=args["min_upgrade_version"],
            migration_url=args.get("migration_url", "https://app.example.com/docs/upgrade"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mobile Client Version & Deprecation Matrix CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
