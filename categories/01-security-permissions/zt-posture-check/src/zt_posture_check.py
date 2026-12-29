"""Offline zero-trust endpoint/device posture evaluator plugin."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import sys
from typing import Any

PLUGIN_ID = "superai-zt-posture-check"

POLICY_PRESETS: dict[str, dict[str, Any]] = {
    "low": {"allow_score": 60, "step_up_score": 40, "max_patch_lag_days": 45, "max_cert_age_days": 365, "require_encryption": True, "require_mfa": False, "require_edr": False},
    "medium": {"allow_score": 75, "step_up_score": 55, "max_patch_lag_days": 30, "max_cert_age_days": 180, "require_encryption": True, "require_mfa": True, "require_edr": False},
    "high": {"allow_score": 85, "step_up_score": 65, "max_patch_lag_days": 14, "max_cert_age_days": 90, "require_encryption": True, "require_mfa": True, "require_edr": True},
    "critical": {"allow_score": 92, "step_up_score": 78, "max_patch_lag_days": 7, "max_cert_age_days": 30, "require_encryption": True, "require_mfa": True, "require_edr": True},
}

SIGNAL_WEIGHTS = {
    "disk_encryption": 20,
    "mfa_binding": 20,
    "os_patch_lag": 20,
    "firewall_state": 12,
    "edr_health": 15,
    "cert_age": 8,
    "screen_lock": 5,
}

REMEDIATION_HINTS = {
    "disk_encryption": "Enable full-disk encryption and escrow the recovery key with MDM.",
    "mfa_binding": "Bind a phishing-resistant hardware or platform MFA authenticator.",
    "os_patch_lag": "Install pending OS security updates and reboot the device.",
    "firewall_state": "Turn on the managed host firewall with default inbound deny.",
    "edr_health": "Restart or update the endpoint detection agent until healthy.",
    "cert_age": "Renew the short-lived mTLS device identity certificate.",
    "screen_lock": "Enable automatic screen lock with timeout <= 5 minutes.",
    "compromised_flag": "Quarantine endpoint immediately and escalate to incident response.",
}

TOOL_SPEC = [
    {
        "name": "score_device_posture",
        "description": "Compute a weighted 0-100 zero-trust posture score for an endpoint metadata dict.",
        "input_schema": {
            "type": "object",
            "properties": {
                "device": {"type": "object"},
                "policy": {"type": "object"},
            },
            "required": ["device"],
        },
    },
    {
        "name": "evaluate_access_decision",
        "description": "Return an allow, step_up, or deny conditional-access verdict for a device and resource tier.",
        "input_schema": {
            "type": "object",
            "properties": {
                "device": {"type": "object"},
                "resource_tier": {"type": "string"},
                "custom_policy": {"type": "object"},
            },
            "required": ["device"],
        },
    },
    {
        "name": "generate_remediation_steps",
        "description": "Generate prioritized remediation instructions for failing posture signals.",
        "input_schema": {
            "type": "object",
            "properties": {
                "device": {"type": "object"},
                "resource_tier": {"type": "string"},
            },
            "required": ["device"],
        },
    },
    {
        "name": "summarize_fleet_posture",
        "description": "Aggregate posture scores, verdicts, and top failing signals across multiple devices.",
        "input_schema": {
            "type": "object",
            "properties": {
                "devices": {"type": "array", "items": {"type": "object"}},
                "resource_tier": {"type": "string"},
            },
            "required": ["devices"],
        },
    },
    {
        "name": "get_posture_policy",
        "description": "Retrieve built-in zero-trust posture policy thresholds for a resource sensitivity tier.",
        "input_schema": {
            "type": "object",
            "properties": {
                "resource_tier": {"type": "string"},
            },
        },
    },
]


def _resolve_policy(tier: str | None, override: dict[str, Any] | None = None) -> tuple[str, dict[str, Any]]:
    name = str(tier or "medium").strip().lower()
    if name not in POLICY_PRESETS:
        raise ValueError(f"Unknown resource_tier '{name}'. Expected one of {sorted(POLICY_PRESETS)}.")
    pol = dict(POLICY_PRESETS[name])
    if isinstance(override, dict):
        pol.update(override)
    return name, pol


def score_device_posture(args: dict[str, Any]) -> dict[str, Any]:
    dev = args.get("device")
    if not isinstance(dev, dict):
        raise ValueError("'device' must be a JSON object.")
    _, pol = _resolve_policy("medium", args.get("policy"))

    checks: list[dict[str, Any]] = []
    earned = 0.0
    total = float(sum(SIGNAL_WEIGHTS.values()))

    def record(signal: str, status: str, frac: float, detail: str) -> None:
        nonlocal earned
        w = SIGNAL_WEIGHTS[signal]
        earned += w * frac
        checks.append({"signal": signal, "weight": w, "status": status, "points": round(w * frac, 2), "detail": detail})

    if dev.get("disk_encrypted", False):
        record("disk_encryption", "pass", 1.0, "Full-disk encryption enabled.")
    else:
        record("disk_encryption", "fail", 0.0, "Disk encryption is disabled.")

    if dev.get("mfa_bound", False):
        record("mfa_binding", "pass", 1.0, "Device-bound MFA verified.")
    else:
        record("mfa_binding", "fail", 0.0, "Device lacks strong MFA binding.")

    lag = float(dev.get("os_patch_lag_days", 999))
    max_lag = float(pol["max_patch_lag_days"])
    if lag <= max_lag:
        record("os_patch_lag", "pass", 1.0, f"OS patch lag {lag}d <= {max_lag}d.")
    elif lag <= max_lag * 2:
        record("os_patch_lag", "warn", 0.5, f"OS patch lag {lag}d exceeds {max_lag}d target.")
    else:
        record("os_patch_lag", "fail", 0.0, f"OS patch lag {lag}d critically exceeds {max_lag}d.")

    if dev.get("firewall_enabled", False):
        record("firewall_state", "pass", 1.0, "Host firewall active.")
    else:
        record("firewall_state", "fail", 0.0, "Host firewall disabled.")

    if dev.get("edr_healthy", False):
        record("edr_health", "pass", 1.0, "EDR agent reporting healthy.")
    else:
        record("edr_health", "fail", 0.0, "EDR agent missing or unhealthy.")

    cert_age = float(dev.get("cert_age_days", 999))
    max_cert = float(pol["max_cert_age_days"])
    if cert_age <= max_cert:
        record("cert_age", "pass", 1.0, f"Device cert age {cert_age}d <= {max_cert}d.")
    elif cert_age <= max_cert * 1.5:
        record("cert_age", "warn", 0.5, f"Device cert age {cert_age}d nearing rotation limit.")
    else:
        record("cert_age", "fail", 0.0, f"Device cert age {cert_age}d exceeds {max_cert}d.")

    if dev.get("screen_lock_enabled", True):
        record("screen_lock", "pass", 1.0, "Screen lock policy enabled.")
    else:
        record("screen_lock", "fail", 0.0, "Screen lock disabled.")

    compromised = bool(dev.get("jailbroken", False) or dev.get("tampered", False))
    score = 0.0 if compromised else round((earned / total) * 100.0, 2)
    return {
        "device_id": str(dev.get("device_id") or "unknown-device"),
        "score": score,
        "compromised": compromised,
        "failed_signals": [c["signal"] for c in checks if c["status"] != "pass"],
        "checks": checks,
    }


def evaluate_access_decision(args: dict[str, Any]) -> dict[str, Any]:
    tier, pol = _resolve_policy(args.get("resource_tier"), args.get("custom_policy"))
    dev = args.get("device")
    posture = score_device_posture({"device": dev, "policy": pol})
    reasons: list[str] = []

    if posture["compromised"]:
        return {
            "device_id": posture["device_id"],
            "resource_tier": tier,
            "score": posture["score"],
            "verdict": "deny",
            "reasons": ["Device flagged compromised/jailbroken."],
            "failed_signals": posture["failed_signals"] + ["compromised_flag"],
        }

    hard_fail = False
    if pol.get("require_encryption") and not dev.get("disk_encrypted", False):
        hard_fail = True
        reasons.append("Policy requires disk encryption.")
    if pol.get("require_mfa") and not dev.get("mfa_bound", False):
        reasons.append("Policy requires bound MFA.")
    if pol.get("require_edr") and not dev.get("edr_healthy", False):
        hard_fail = True
        reasons.append("Policy requires healthy EDR agent.")

    score = posture["score"]
    if hard_fail or score < pol["step_up_score"]:
        verdict = "deny"
        if score < pol["step_up_score"]:
            reasons.append(f"Score {score} below deny threshold {pol['step_up_score']}.")
    elif score >= pol["allow_score"] and not (pol.get("require_mfa") and not dev.get("mfa_bound", False)):
        verdict = "allow"
        reasons.append(f"Score {score} meets allow threshold {pol['allow_score']}.")
    else:
        verdict = "step_up"
        reasons.append("Conditional access requires step-up authentication or remediation.")

    return {
        "device_id": posture["device_id"],
        "resource_tier": tier,
        "score": score,
        "verdict": verdict,
        "reasons": reasons,
        "failed_signals": posture["failed_signals"],
    }


def generate_remediation_steps(args: dict[str, Any]) -> dict[str, Any]:
    ev = evaluate_access_decision(args)
    steps = [
        {"signal": sig, "action": REMEDIATION_HINTS.get(sig, f"Remediate signal '{sig}'.")}
        for sig in ev["failed_signals"]
    ]
    return {
        "device_id": ev["device_id"],
        "resource_tier": ev["resource_tier"],
        "current_verdict": ev["verdict"],
        "current_score": ev["score"],
        "step_count": len(steps),
        "steps": steps,
    }


def summarize_fleet_posture(args: dict[str, Any]) -> dict[str, Any]:
    devices = args.get("devices")
    if not isinstance(devices, list) or not devices:
        raise ValueError("'devices' must be a non-empty list.")
    tier = args.get("resource_tier") or "medium"

    verdict_counts = Counter()
    signal_counts = Counter()
    scores: list[float] = []
    entries = []
    for d in devices:
        ev = evaluate_access_decision({"device": d, "resource_tier": tier})
        verdict_counts[ev["verdict"]] += 1
        scores.append(ev["score"])
        for sig in ev["failed_signals"]:
            signal_counts[sig] += 1
        entries.append({"device_id": ev["device_id"], "score": ev["score"], "verdict": ev["verdict"]})

    total = len(entries)
    return {
        "resource_tier": str(tier).lower(),
        "device_count": total,
        "avg_score": round(sum(scores) / total, 2),
        "allow_rate_pct": round((verdict_counts["allow"] / total) * 100.0, 2),
        "verdict_counts": {"allow": verdict_counts["allow"], "step_up": verdict_counts["step_up"], "deny": verdict_counts["deny"]},
        "top_failing_signals": [{"signal": k, "count": v} for k, v in signal_counts.most_common(6)],
        "devices": entries,
    }


def get_posture_policy(args: dict[str, Any]) -> dict[str, Any]:
    tier, pol = _resolve_policy(args.get("resource_tier"))
    return {"resource_tier": tier, "policy": pol}


_HANDLERS = {
    "score_device_posture": score_device_posture,
    "evaluate_access_decision": evaluate_access_decision,
    "generate_remediation_steps": generate_remediation_steps,
    "summarize_fleet_posture": summarize_fleet_posture,
    "get_posture_policy": get_posture_policy,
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
    parser = argparse.ArgumentParser(description="Zero-trust device posture evaluator CLI.")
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
