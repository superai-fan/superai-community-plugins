"""Pure-stdlib offline API-key lifecycle, naming, and rotation policy auditor."""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-api-key-policy-chk"

_PREFIX_RE = re.compile(r"^[a-z][a-z0-9]{1,15}_(?:prod|stg|stage|dev|test|live)_[a-z0-9_]*$")
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_key_inventory",
        "description": "Audit API-key metadata records for expiry, age, ownership, scopes, and staleness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keys": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "max_age_days": {"type": "integer"},
                "stale_days": {"type": "integer"},
            },
            "required": ["keys"],
        },
    },
    {
        "name": "check_key_naming",
        "description": "Validate API-key prefix naming and environment conventions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prefixes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["prefixes"],
        },
    },
    {
        "name": "plan_rotation_schedule",
        "description": "Generate a prioritized P0/P1/P2 rotation schedule for key metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keys": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "rotation_days": {"type": "integer"},
            },
            "required": ["keys"],
        },
    },
    {
        "name": "evaluate_key_policy",
        "description": "Score an API-key lifecycle policy configuration against baseline caps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "diff_key_inventories",
        "description": "Diff two API-key metadata inventory snapshots for drift and scope expansion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "array", "items": {"type": "object"}},
                "after": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["before", "after"],
        },
    },
]


def _parse_date(raw: str | None) -> _dt.datetime | None:
    if not raw:
        return None
    s = str(raw).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = _dt.datetime.fromisoformat(s)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 date '{raw}': {exc}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_dt.timezone.utc)
    return dt.astimezone(_dt.timezone.utc)


def _now_utc(as_of: str | None) -> _dt.datetime:
    return _parse_date(as_of) if as_of else _dt.datetime.now(tz=_dt.timezone.utc)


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


def check_key_naming(prefixes: list[str]) -> dict[str, Any]:
    """Validate structured API-key prefixes (e.g. '<svc>_<env>_')."""
    if not isinstance(prefixes, list):
        raise ValueError("prefixes must be a list of strings")
    results: list[dict[str, Any]] = []
    invalid_count = 0
    for raw in prefixes:
        p = str(raw).strip()
        ok = bool(_PREFIX_RE.match(p)) and p.endswith("_")
        reason = ""
        if not ok:
            invalid_count += 1
            if not p:
                reason = "empty_prefix"
            elif not p.endswith("_"):
                reason = "missing_trailing_underscore"
            elif "_" not in p:
                reason = "missing_service_env_segments"
            else:
                reason = "invalid_prefix_format"
        results.append({"prefix": p, "valid": ok, "reason": reason})
    return {
        "total": len(results),
        "valid_count": len(results) - invalid_count,
        "invalid_count": invalid_count,
        "results": results,
    }


def audit_key_inventory(
    keys: list[dict[str, Any]],
    as_of: str | None = None,
    max_age_days: int = 90,
    stale_days: int = 30,
) -> dict[str, Any]:
    """Audit API-key metadata records for lifecycle and least-privilege compliance."""
    if not isinstance(keys, list):
        raise ValueError("keys must be a list of objects")
    now = _now_utc(as_of)
    findings: list[dict[str, str]] = []
    active_count = 0

    for idx, k in enumerate(keys):
        if not isinstance(k, dict):
            continue
        kid = str(k.get("id", f"key-{idx + 1}"))
        status = str(k.get("status", "active")).strip().lower()
        if status != "active":
            continue
        active_count += 1

        prefix = str(k.get("prefix", "")).strip()
        owner = str(k.get("owner", "")).strip()
        scopes = [str(s).strip() for s in (k.get("scopes") or []) if str(s).strip()]
        created = _parse_date(k.get("created_at"))
        expires = _parse_date(k.get("expires_at"))
        last_used = _parse_date(k.get("last_used_at"))

        if not owner:
            findings.append({"rule_id": "KEY-NO-OWNER", "severity": "medium", "target": kid, "message": f"Active key '{kid}' has no owner assigned."})
        if prefix and not (_PREFIX_RE.match(prefix) and prefix.endswith("_")):
            findings.append({"rule_id": "KEY-BAD-PREFIX", "severity": "low", "target": kid, "message": f"Key '{kid}' prefix '{prefix}' violates '<svc>_<env>_' convention."})
        if not scopes or "*" in scopes or "*:*" in scopes:
            findings.append({"rule_id": "KEY-OVERBROAD-SCOPE", "severity": "high", "target": kid, "message": f"Key '{kid}' has empty or wildcard scopes ({scopes})."})

        if expires is None:
            findings.append({"rule_id": "KEY-NO-EXPIRY", "severity": "high", "target": kid, "message": f"Active key '{kid}' has no expiration date."})
        elif expires <= now:
            findings.append({"rule_id": "KEY-EXPIRED-ACTIVE", "severity": "critical", "target": kid, "message": f"Key '{kid}' expired on {expires.date().isoformat()} but remains active."})
        elif (expires - now).days <= 7:
            findings.append({"rule_id": "KEY-EXPIRING-SOON", "severity": "medium", "target": kid, "message": f"Key '{kid}' expires in {(expires - now).days} day(s)."})

        if created is not None:
            age = (now - created).days
            if age > max_age_days:
                findings.append({"rule_id": "KEY-ROTATION-OVERDUE", "severity": "high", "target": kid, "message": f"Key '{kid}' age ({age}d) exceeds max_age_days ({max_age_days}d)."})

        if last_used is not None:
            idle = (now - last_used).days
            if idle > stale_days:
                findings.append({"rule_id": "KEY-STALE-UNUSED", "severity": "medium", "target": kid, "message": f"Key '{kid}' unused for {idle}d (> {stale_days}d)."})

    res = _score(findings)
    res["total_keys"] = len(keys)
    res["active_keys"] = active_count
    return res


def plan_rotation_schedule(
    keys: list[dict[str, Any]],
    as_of: str | None = None,
    rotation_days: int = 90,
) -> dict[str, Any]:
    """Build a prioritized P0/P1/P2 rotation schedule."""
    if not isinstance(keys, list):
        raise ValueError("keys must be a list")
    now = _now_utc(as_of)
    schedule: list[dict[str, Any]] = []
    for idx, k in enumerate(keys):
        if not isinstance(k, dict) or str(k.get("status", "active")).lower() != "active":
            continue
        kid = str(k.get("id", f"key-{idx + 1}"))
        created = _parse_date(k.get("created_at"))
        expires = _parse_date(k.get("expires_at"))
        scopes = [str(s) for s in (k.get("scopes") or [])]

        age_days = (now - created).days if created else None
        days_to_expiry = (expires - now).days if expires else None
        if (days_to_expiry is not None and days_to_expiry <= 7) or (age_days is not None and age_days > rotation_days) or "*" in scopes:
            priority, reason = "P0", "Expired/expiring <=7d, overdue rotation, or wildcard scope."
        elif (days_to_expiry is not None and days_to_expiry <= 30) or (age_days is not None and age_days >= rotation_days - 15) or expires is None:
            priority, reason = "P1", "Due for rotation within 30d or missing expiry."
        else:
            priority, reason = "P2", "Healthy; schedule standard rolling rotation."

        due_date = (created + _dt.timedelta(days=rotation_days)).date().isoformat() if created else ""
        schedule.append({
            "id": kid,
            "owner": str(k.get("owner", "")),
            "priority": priority,
            "age_days": age_days,
            "days_to_expiry": days_to_expiry,
            "target_rotation_date": due_date,
            "reason": reason,
        })
    rank = {"P0": 0, "P1": 1, "P2": 2}
    schedule.sort(key=lambda item: (rank[item["priority"]], -(item["age_days"] or 0), item["id"]))
    counts = {"P0": 0, "P1": 0, "P2": 0}
    for s in schedule:
        counts[s["priority"]] += 1
    return {"total_scheduled": len(schedule), "priority_counts": counts, "schedule": schedule}


def evaluate_key_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Score an API-key lifecycle policy object against recommended baselines."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    findings: list[dict[str, str]] = []
    max_ttl = int(policy.get("max_ttl_days", 0))
    rot_days = int(policy.get("rotation_days", 0))
    stale_days = int(policy.get("stale_revoke_days", 0))

    if max_ttl <= 0:
        findings.append({"rule_id": "POL-NO-MAX-TTL", "severity": "critical", "target": "max_ttl_days", "message": "Policy allows non-expiring API keys."})
    elif max_ttl > 180:
        findings.append({"rule_id": "POL-LONG-MAX-TTL", "severity": "high", "target": "max_ttl_days", "message": f"max_ttl_days ({max_ttl}d) exceeds 180-day ceiling."})
    if rot_days <= 0 or rot_days > 180:
        findings.append({"rule_id": "POL-WEAK-ROTATION", "severity": "medium", "target": "rotation_days", "message": f"rotation_days ({rot_days}d) should be between 1 and 180 days."})
    if stale_days <= 0 or stale_days > 90:
        findings.append({"rule_id": "POL-STALE-WINDOW", "severity": "medium", "target": "stale_revoke_days", "message": f"stale_revoke_days ({stale_days}d) should be <= 90 days."})
    if not policy.get("require_owner", False):
        findings.append({"rule_id": "POL-OWNER-OPTIONAL", "severity": "medium", "target": "require_owner", "message": "Keys should require explicit team/owner attribution."})
    if not policy.get("require_scoped", False):
        findings.append({"rule_id": "POL-SCOPES-OPTIONAL", "severity": "high", "target": "require_scoped", "message": "Keys should require explicit least-privilege scopes."})
    return _score(findings)


def diff_key_inventories(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare before/after API-key metadata snapshots."""
    if not isinstance(before, list) or not isinstance(after, list):
        raise ValueError("before and after must be lists")
    map_b = {str(k["id"]): k for k in before if isinstance(k, dict) and k.get("id")}
    map_a = {str(k["id"]): k for k in after if isinstance(k, dict) and k.get("id")}
    added = sorted(set(map_a) - set(map_b))
    removed = sorted(set(map_b) - set(map_a))
    scope_expanded: list[dict[str, Any]] = []
    status_changed: list[dict[str, Any]] = []
    for kid in sorted(set(map_a) & set(map_b)):
        sb = {str(s) for s in (map_b[kid].get("scopes") or [])}
        sa = {str(s) for s in (map_a[kid].get("scopes") or [])}
        if sa - sb:
            scope_expanded.append({"id": kid, "added_scopes": sorted(sa - sb)})
        if map_b[kid].get("status") != map_a[kid].get("status"):
            status_changed.append({"id": kid, "from": map_b[kid].get("status"), "to": map_a[kid].get("status")})
    return {
        "added": added,
        "removed": removed,
        "scope_expanded": scope_expanded,
        "status_changed": status_changed,
        "summary": {
            "before_total": len(map_b),
            "after_total": len(map_a),
            "added": len(added),
            "removed": len(removed),
            "scope_expanded": len(scope_expanded),
        },
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_key_inventory":
            result = audit_key_inventory(
                args["keys"],
                as_of=args.get("as_of"),
                max_age_days=int(args.get("max_age_days", 90)),
                stale_days=int(args.get("stale_days", 30)),
            )
        elif tool_name == "check_key_naming":
            result = check_key_naming(args["prefixes"])
        elif tool_name == "plan_rotation_schedule":
            result = plan_rotation_schedule(
                args["keys"],
                as_of=args.get("as_of"),
                rotation_days=int(args.get("rotation_days", 90)),
            )
        elif tool_name == "evaluate_key_policy":
            result = evaluate_key_policy(args["policy"])
        elif tool_name == "diff_key_inventories":
            result = diff_key_inventories(args["before"], args["after"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="API-key lifecycle & rotation auditor")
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
