"""Offline API abuse, enumeration, and credential-stuffing policy analyzer."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-api-rate-abuse-qa"

CLASS_BASELINES: dict[str, dict[str, Any]] = {
    "auth": {"max_rpm": 20, "max_burst": 5, "max_lockout_after": 5, "require_jitter": True, "require_captcha_hook": True},
    "otp": {"max_rpm": 6, "max_burst": 2, "max_lockout_after": 3, "require_jitter": True, "require_captcha_hook": True},
    "reset": {"max_rpm": 5, "max_burst": 2, "max_lockout_after": 3, "require_jitter": True, "require_captcha_hook": True},
    "export": {"max_rpm": 10, "max_burst": 3, "max_lockout_after": 10, "require_jitter": False, "require_captcha_hook": False},
    "search": {"max_rpm": 60, "max_burst": 15, "max_lockout_after": 20, "require_jitter": False, "require_captcha_hook": False},
    "general": {"max_rpm": 120, "max_burst": 30, "max_lockout_after": 30, "require_jitter": False, "require_captcha_hook": False},
}

TRAILING_ID_RE = re.compile(r"/(\d+)$")

TOOL_SPEC = [
    {
        "name": "audit_endpoint_rules",
        "description": "Audit API endpoint rate-limit, burst, lockout, and jitter policies against class baselines.",
        "input_schema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["endpoints"],
        },
    },
    {
        "name": "detect_credential_stuffing",
        "description": "Detect credential-stuffing and password-spray signatures in synthetic login traces.",
        "input_schema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "min_unique_users": {"type": "integer"},
                "min_fail_ratio": {"type": "number"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "detect_enumeration",
        "description": "Detect sequential ID probing and high 403/404 enumeration ratios in request traces.",
        "input_schema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "min_not_found_ratio": {"type": "number"},
                "min_requests": {"type": "integer"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "simulate_lockout_backoff",
        "description": "Compute exponential lockout backoff schedule with deterministic jitter bounds.",
        "input_schema": {
            "type": "object",
            "properties": {
                "attempts": {"type": "integer"},
                "base_sec": {"type": "number"},
                "max_sec": {"type": "number"},
                "jitter_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "recommend_endpoint_policy",
        "description": "Return hardened baseline rate-limit and lockout settings for an endpoint class.",
        "input_schema": {
            "type": "object",
            "properties": {
                "endpoint_class": {"type": "string"},
            },
            "required": ["endpoint_class"],
        },
    },
]


def audit_endpoint_rules(args: dict[str, Any]) -> dict[str, Any]:
    endpoints = args.get("endpoints")
    if not isinstance(endpoints, list):
        raise ValueError("'endpoints' must be a list of objects.")

    findings: list[dict[str, Any]] = []
    for idx, ep in enumerate(endpoints):
        if not isinstance(ep, dict):
            continue
        path = str(ep.get("path") or f"/endpoint-{idx + 1}")
        cls = str(ep.get("class") or "general").strip().lower()
        base = CLASS_BASELINES.get(cls, CLASS_BASELINES["general"])

        rpm = ep.get("rpm")
        if not isinstance(rpm, (int, float)) or rpm <= 0:
            findings.append({"path": path, "code": "MISSING_RATE_LIMIT", "severity": "critical", "message": "Endpoint has no RPM rate limit configured."})
        elif rpm > base["max_rpm"]:
            findings.append({"path": path, "code": "RPM_TOO_HIGH", "severity": "high", "message": f"RPM {rpm} exceeds {cls} baseline {base['max_rpm']}."})

        burst = ep.get("burst")
        if isinstance(burst, (int, float)) and burst > base["max_burst"]:
            findings.append({"path": path, "code": "BURST_TOO_HIGH", "severity": "medium", "message": f"Burst {burst} exceeds {cls} baseline {base['max_burst']}."})

        lockout = ep.get("lockout_after")
        if cls in ("auth", "otp", "reset"):
            if not isinstance(lockout, (int, float)) or lockout <= 0:
                findings.append({"path": path, "code": "MISSING_LOCKOUT", "severity": "critical", "message": f"{cls} endpoint lacks lockout threshold."})
            elif lockout > base["max_lockout_after"]:
                findings.append({"path": path, "code": "LOCKOUT_TOO_LOOSE", "severity": "high", "message": f"Lockout after {lockout} exceeds {base['max_lockout_after']}."})

        if base["require_jitter"] and not ep.get("jitter", False):
            findings.append({"path": path, "code": "MISSING_LOCKOUT_JITTER", "severity": "medium", "message": "Add jitter to lockout/retry delays to avoid predictable probing."})
        if base["require_captcha_hook"] and not ep.get("challenge_hook", False):
            findings.append({"path": path, "code": "MISSING_CHALLENGE_HOOK", "severity": "low", "message": "Recommend adaptive challenge hook after repeated failures."})

    high_or_crit = sum(1 for f in findings if f["severity"] in ("critical", "high"))
    return {
        "endpoint_count": len(endpoints),
        "finding_count": len(findings),
        "high_or_critical_count": high_or_crit,
        "compliant": high_or_crit == 0,
        "findings": findings,
    }


def detect_credential_stuffing(args: dict[str, Any]) -> dict[str, Any]:
    events = args.get("events")
    if not isinstance(events, list):
        raise ValueError("'events' must be a list of objects.")
    min_users = int(args.get("min_unique_users", 4))
    min_fail_ratio = float(args.get("min_fail_ratio", 0.75))

    by_client: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_user: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in events:
        if not isinstance(ev, dict):
            continue
        client = str(ev.get("client") or "unknown")
        user = str(ev.get("user") or "").lower()
        by_client[client].append(ev)
        if user:
            by_user[user].append(ev)

    flagged_clients = []
    for client, items in sorted(by_client.items()):
        fails = [e for e in items if int(e.get("status", 200)) in (401, 403, 429)]
        unique_users = {str(e.get("user") or "").lower() for e in fails if e.get("user")}
        ratio = len(fails) / len(items) if items else 0.0
        if len(unique_users) >= min_users and ratio >= min_fail_ratio:
            flagged_clients.append({
                "client": client,
                "attempts": len(items),
                "failures": len(fails),
                "unique_users_targeted": len(unique_users),
                "fail_ratio": round(ratio, 4),
                "pattern": "credential_stuffing",
            })

    distributed_targets = []
    for user, items in sorted(by_user.items()):
        fails = [e for e in items if int(e.get("status", 200)) in (401, 403)]
        unique_clients = {str(e.get("client") or "") for e in fails if e.get("client")}
        if len(unique_clients) >= 3 and len(fails) >= 4:
            distributed_targets.append({
                "user": user,
                "failed_attempts": len(fails),
                "distinct_clients": len(unique_clients),
                "pattern": "distributed_brute_force",
            })

    return {
        "total_events": len(events),
        "flagged_clients": flagged_clients,
        "distributed_targets": distributed_targets,
        "abuse_detected": bool(flagged_clients or distributed_targets),
    }


def detect_enumeration(args: dict[str, Any]) -> dict[str, Any]:
    events = args.get("events")
    if not isinstance(events, list):
        raise ValueError("'events' must be a list of objects.")
    min_ratio = float(args.get("min_not_found_ratio", 0.5))
    min_reqs = int(args.get("min_requests", 5))

    by_client: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in events:
        if isinstance(ev, dict):
            by_client[str(ev.get("client") or "unknown")].append(ev)

    suspects = []
    for client, items in sorted(by_client.items()):
        if len(items) < min_reqs:
            continue
        not_found = sum(1 for e in items if int(e.get("status", 200)) in (403, 404))
        ratio = not_found / len(items)
        distinct_paths = {str(e.get("path") or "") for e in items if e.get("path")}
        ids = []
        for e in items:
            m = TRAILING_ID_RE.search(str(e.get("path") or ""))
            if m:
                ids.append(int(m.group(1)))
        sequential_hits = 0
        for i in range(1, len(ids)):
            if abs(ids[i] - ids[i - 1]) == 1:
                sequential_hits += 1
        is_seq = sequential_hits >= 3
        if is_seq or (ratio >= min_ratio and len(distinct_paths) >= 4):
            suspects.append({
                "client": client,
                "request_count": len(items),
                "not_found_or_denied": not_found,
                "error_ratio": round(ratio, 4),
                "distinct_paths": len(distinct_paths),
                "sequential_id_hits": sequential_hits,
                "enumeration_type": "sequential_id" if is_seq else "high_miss_probe",
            })

    return {
        "total_events": len(events),
        "suspect_count": len(suspects),
        "suspects": suspects,
        "enumeration_detected": bool(suspects),
    }


def simulate_lockout_backoff(args: dict[str, Any]) -> dict[str, Any]:
    attempts = int(args.get("attempts", 6))
    base_sec = float(args.get("base_sec", 5.0))
    max_sec = float(args.get("max_sec", 900.0))
    jitter_pct = max(0.0, min(0.5, float(args.get("jitter_pct", 0.2))))
    if attempts < 1 or base_sec <= 0 or max_sec < base_sec:
        raise ValueError("Invalid backoff parameters.")

    schedule = []
    for n in range(1, attempts + 1):
        raw = min(max_sec, base_sec * (2 ** (n - 1)))
        schedule.append({
            "attempt": n,
            "base_delay_sec": round(raw, 2),
            "min_with_jitter_sec": round(raw * (1.0 - jitter_pct), 2),
            "max_with_jitter_sec": round(raw * (1.0 + jitter_pct), 2),
        })
    return {
        "attempts": attempts,
        "jitter_pct": jitter_pct,
        "total_base_wait_sec": round(sum(s["base_delay_sec"] for s in schedule), 2),
        "schedule": schedule,
    }


def recommend_endpoint_policy(args: dict[str, Any]) -> dict[str, Any]:
    cls = str(args.get("endpoint_class") or "").strip().lower()
    if cls not in CLASS_BASELINES:
        raise ValueError(f"Unknown endpoint_class '{cls}'. Expected one of {sorted(CLASS_BASELINES)}.")
    return {"endpoint_class": cls, "recommended_policy": dict(CLASS_BASELINES[cls])}


_HANDLERS = {
    "audit_endpoint_rules": audit_endpoint_rules,
    "detect_credential_stuffing": detect_credential_stuffing,
    "detect_enumeration": detect_enumeration,
    "simulate_lockout_backoff": simulate_lockout_backoff,
    "recommend_endpoint_policy": recommend_endpoint_policy,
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
    parser = argparse.ArgumentParser(description="API abuse and enumeration analyzer CLI.")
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
