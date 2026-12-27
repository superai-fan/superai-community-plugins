"""Mobile Session Timeout & Lock-Flow Auditor - stdlib only.

Audits declarative mobile auth/session timeout and biometric lock policies,
simulates state-machine lock/unlock/fail/refresh flows, and checks token
refresh race conditions.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-biometric-qa"

SECURITY_PROFILES: dict[str, dict[str, Any]] = {
    "consumer": {
        "idle_timeout_sec": 900,
        "background_grace_sec": 120,
        "absolute_session_ttl_sec": 86400 * 30,
        "biometric_enabled": True,
        "pin_fallback": True,
        "max_failed_attempts": 5,
        "lockout_sec": 300,
        "blur_app_switcher": True,
        "refresh_mutex": True,
        "offline_grace_sec": 86400 * 3,
        "require_reauth_on_biometric_change": True,
    },
    "enterprise": {
        "idle_timeout_sec": 300,
        "background_grace_sec": 30,
        "absolute_session_ttl_sec": 86400 * 7,
        "biometric_enabled": True,
        "pin_fallback": True,
        "max_failed_attempts": 5,
        "lockout_sec": 900,
        "blur_app_switcher": True,
        "refresh_mutex": True,
        "offline_grace_sec": 86400,
        "require_reauth_on_biometric_change": True,
    },
    "high_assurance": {
        "idle_timeout_sec": 120,
        "background_grace_sec": 0,
        "absolute_session_ttl_sec": 86400,
        "biometric_enabled": True,
        "pin_fallback": True,
        "max_failed_attempts": 3,
        "lockout_sec": 1800,
        "blur_app_switcher": True,
        "refresh_mutex": True,
        "offline_grace_sec": 3600,
        "require_reauth_on_biometric_change": True,
    },
}

_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_session_policy",
        "description": "Audit a declarative mobile session timeout and biometric lock policy for UX and security gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object", "description": "Mobile session/lock policy dict."},
                "tier": {"type": "string", "enum": list(SECURITY_PROFILES.keys()), "description": "Reference assurance tier (default enterprise)."},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "simulate_lock_flow",
        "description": "Simulate a sequence of mobile lifecycle/auth events against a session lock state machine.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object", "description": "Mobile session/lock policy dict."},
                "events": {"type": "array", "description": "List of {type, elapsed_sec} event dicts."},
            },
            "required": ["policy", "events"],
        },
    },
    {
        "name": "check_refresh_race",
        "description": "Evaluate concurrent token-refresh timing overlap with or without a single-flight mutex.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request_starts_ms": {"type": "array", "items": {"type": "integer"}, "description": "Timestamps (ms) when concurrent calls trigger refresh."},
                "refresh_duration_ms": {"type": "integer", "description": "Server token-refresh round-trip duration in ms (default 350)."},
                "refresh_mutex": {"type": "boolean", "description": "Whether single-flight mutex coalescing is enabled."},
                "rotating_refresh_tokens": {"type": "boolean", "description": "Whether server revokes old refresh token on reuse (default true)."},
            },
            "required": ["request_starts_ms"],
        },
    },
    {
        "name": "recommend_security_profile",
        "description": "Return a recommended mobile session timeout and biometric lock policy preset for a given assurance tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": list(SECURITY_PROFILES.keys()), "description": "Target assurance tier."},
            },
            "required": ["tier"],
        },
    },
]


def audit_session_policy(
    policy: dict[str, Any],
    tier: str = "enterprise",
) -> dict[str, Any]:
    """Audit mobile session timeout and biometric lock-flow policy rules."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    t_key = str(tier or "enterprise").strip().lower()
    if t_key not in SECURITY_PROFILES:
        raise ValueError(f"Unsupported tier '{t_key}'")

    ref = SECURITY_PROFILES[t_key]
    findings: list[dict[str, str]] = []

    def _add(rule_id: str, severity: str, message: str) -> None:
        findings.append({"rule_id": rule_id, "severity": severity, "message": message})

    idle = int(policy.get("idle_timeout_sec", 0))
    bg_grace = int(policy.get("background_grace_sec", 0))
    abs_ttl = int(policy.get("absolute_session_ttl_sec", 0))
    bio = bool(policy.get("biometric_enabled", False))
    pin = bool(policy.get("pin_fallback", False))
    max_fail = int(policy.get("max_failed_attempts", 0))
    blur = bool(policy.get("blur_app_switcher", False))
    mutex = bool(policy.get("refresh_mutex", False))
    offline = int(policy.get("offline_grace_sec", 0))
    reauth_bio_change = bool(policy.get("require_reauth_on_biometric_change", False))

    if idle <= 0:
        _add("MBQ-001", "HIGH", "idle_timeout_sec must be a positive duration.")
    elif idle > ref["idle_timeout_sec"]:
        _add("MBQ-002", "MEDIUM", f"idle_timeout_sec ({idle}s) exceeds {t_key} recommendation ({ref['idle_timeout_sec']}s).")

    if bg_grace < 0:
        _add("MBQ-003", "HIGH", "background_grace_sec cannot be negative.")
    elif bg_grace > ref["background_grace_sec"]:
        _add("MBQ-004", "MEDIUM", f"background_grace_sec ({bg_grace}s) exceeds {t_key} recommendation ({ref['background_grace_sec']}s).")

    if abs_ttl <= 0 or abs_ttl < idle:
        _add("MBQ-005", "HIGH", "absolute_session_ttl_sec must be positive and >= idle_timeout_sec.")

    if bio and not pin:
        _add("MBQ-006", "MEDIUM", "biometric_enabled without pin_fallback can strand users after sensor lockout.")

    if bio and not reauth_bio_change:
        _add("MBQ-007", "HIGH", "Missing require_reauth_on_biometric_change allows newly enrolled biometrics to unlock existing sessions.")

    if max_fail <= 0 or max_fail > 10:
        _add("MBQ-008", "HIGH", f"max_failed_attempts ({max_fail}) should be between 1 and 10 to prevent brute force.")

    if not blur:
        _add("MBQ-009", "MEDIUM", "blur_app_switcher is disabled; OS task switcher snapshots may expose sensitive UI.")

    if not mutex:
        _add("MBQ-010", "HIGH", "refresh_mutex is disabled; concurrent calls can race and revoke rotating refresh tokens.")

    if offline > ref["offline_grace_sec"]:
        _add("MBQ-011", "MEDIUM", f"offline_grace_sec ({offline}s) exceeds {t_key} ceiling ({ref['offline_grace_sec']}s).")

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_sev = 0
    for f in findings:
        counts[f["severity"]] += 1
        max_sev = max(max_sev, _SEVERITY_RANK[f["severity"]])

    return {
        "passed": max_sev < _SEVERITY_RANK["HIGH"],
        "tier": t_key,
        "counts": counts,
        "findings": findings,
    }


def simulate_lock_flow(
    policy: dict[str, Any],
    events: list[dict[str, Any]],
) -> dict[str, Any]:
    """Simulate a sequence of mobile lifecycle/auth events against the lock state machine."""
    if not isinstance(policy, dict) or not isinstance(events, list):
        raise ValueError("policy must be an object and events must be a list")

    idle_cap = max(1, int(policy.get("idle_timeout_sec", 300)))
    bg_grace = max(0, int(policy.get("background_grace_sec", 30)))
    abs_ttl = max(idle_cap, int(policy.get("absolute_session_ttl_sec", 86400)))
    max_fail = max(1, int(policy.get("max_failed_attempts", 5)))
    offline_cap = max(0, int(policy.get("offline_grace_sec", 86400)))
    bio_ok = bool(policy.get("biometric_enabled", True))
    pin_ok = bool(policy.get("pin_fallback", True))

    state = "unlocked"
    session_age = 0
    bg_elapsed = 0
    offline_elapsed = 0
    failed_attempts = 0
    trace: list[dict[str, Any]] = []

    for idx, ev in enumerate(events, start=1):
        if not isinstance(ev, dict):
            continue
        etype = str(ev.get("type") or "").strip().lower()
        dt = max(0, int(ev.get("elapsed_sec", 0)))
        session_age += dt
        note = ""

        if session_age >= abs_ttl and state != "logged_out":
            state = "logged_out"
            note = "absolute_session_ttl_expired"
        elif etype == "background":
            if state == "unlocked":
                state = "background"
                bg_elapsed = 0
        elif etype == "foreground":
            bg_elapsed += dt
            if state == "background":
                if bg_elapsed > bg_grace:
                    state = "locked"
                    note = "background_grace_exceeded"
                else:
                    state = "unlocked"
                    note = "resumed_within_grace"
        elif etype == "idle":
            if state == "unlocked" and dt >= idle_cap:
                state = "locked"
                note = "idle_timeout_locked"
        elif etype == "go_offline":
            offline_elapsed += dt
            if offline_elapsed > offline_cap and state == "unlocked":
                state = "locked"
                note = "offline_grace_exceeded"
        elif etype == "unlock_biometric":
            if state == "locked" and bio_ok:
                state = "unlocked"
                failed_attempts = 0
                note = "biometric_unlock_ok"
            elif state == "locked":
                note = "biometric_disabled"
        elif etype == "unlock_pin":
            if state == "locked" and pin_ok:
                state = "unlocked"
                failed_attempts = 0
                note = "pin_unlock_ok"
            elif state == "locked":
                note = "pin_fallback_disabled"
        elif etype == "fail_auth":
            if state == "locked":
                failed_attempts += 1
                if failed_attempts >= max_fail:
                    state = "logged_out"
                    note = "max_failed_attempts_forced_logout"
                else:
                    note = f"auth_fail_{failed_attempts}_of_{max_fail}"
        elif etype == "logout":
            state = "logged_out"
            note = "explicit_logout"

        trace.append(
            {
                "step": idx,
                "event": etype,
                "elapsed_sec": dt,
                "state": state,
                "failed_attempts": failed_attempts,
                "note": note,
            }
        )

    return {
        "final_state": state,
        "session_age_sec": session_age,
        "failed_attempts": failed_attempts,
        "step_count": len(trace),
        "trace": trace,
    }


def check_refresh_race(
    request_starts_ms: list[int],
    refresh_duration_ms: int = 350,
    refresh_mutex: bool = False,
    rotating_refresh_tokens: bool = True,
) -> dict[str, Any]:
    """Detect overlapping concurrent token-refresh attempts."""
    if not isinstance(request_starts_ms, list) or not request_starts_ms:
        raise ValueError("request_starts_ms must be a non-empty list")
    starts = sorted(int(t) for t in request_starts_ms)
    dur = max(10, int(refresh_duration_ms))

    overlapping_pairs = 0
    if not refresh_mutex:
        for i in range(len(starts)):
            end_i = starts[i] + dur
            for j in range(i + 1, len(starts)):
                if starts[j] < end_i:
                    overlapping_pairs += 1

    risk_logout = bool(rotating_refresh_tokens and overlapping_pairs > 0)
    return {
        "refresh_mutex": bool(refresh_mutex),
        "rotating_refresh_tokens": bool(rotating_refresh_tokens),
        "refresh_duration_ms": dur,
        "concurrent_call_count": len(starts),
        "overlapping_pairs": overlapping_pairs,
        "token_revocation_risk": risk_logout,
        "network_refreshes_issued": 1 if refresh_mutex else (1 + (1 if overlapping_pairs else 0)),
        "verdict": "SAFE" if not risk_logout else "RACE_RISK",
    }


def recommend_security_profile(tier: str) -> dict[str, Any]:
    """Return a recommended session/lock policy preset for the target tier."""
    t_key = str(tier or "").strip().lower()
    if t_key not in SECURITY_PROFILES:
        raise ValueError(f"Unsupported tier '{t_key}'")
    return {
        "tier": t_key,
        "policy": dict(SECURITY_PROFILES[t_key]),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_session_policy":
        return audit_session_policy(policy=args["policy"], tier=args.get("tier", "enterprise"))
    if name == "simulate_lock_flow":
        return simulate_lock_flow(policy=args["policy"], events=args["events"])
    if name == "check_refresh_race":
        return check_refresh_race(
            request_starts_ms=args["request_starts_ms"],
            refresh_duration_ms=args.get("refresh_duration_ms", 350),
            refresh_mutex=args.get("refresh_mutex", False),
            rotating_refresh_tokens=args.get("rotating_refresh_tokens", True),
        )
    if name == "recommend_security_profile":
        return recommend_security_profile(tier=args["tier"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mobile Session Timeout & Lock-Flow Auditor CLI")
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
