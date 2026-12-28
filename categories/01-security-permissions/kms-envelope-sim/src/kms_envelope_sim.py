"""Pure metadata KMS envelope encryption and DEK/KEK rotation policy simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-kms-envelope-sim"

APPROVED_ALGS = {"aes-256-gcm", "chacha20-poly1305", "aes-256-kwp", "rsa-oaep-sha256"}
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "pending_import": {"enabled", "pending_deletion"},
    "enabled": {"disabled", "pending_deletion"},
    "disabled": {"enabled", "pending_deletion"},
    "pending_deletion": {"disabled", "destroyed"},
    "destroyed": set(),
}

TOOL_SPEC = [
    {
        "name": "simulate_dek_cache",
        "description": "Simulate data-key (DEK) cache TTL and max-message caps for KMS call volume and exposure.",
        "input_schema": {
            "type": "object",
            "properties": {
                "encrypt_rps": {"type": "number"},
                "cache_ttl_sec": {"type": "number"},
                "max_messages_per_dek": {"type": "integer"},
                "cost_per_10k_calls": {"type": "number"},
            },
            "required": ["encrypt_rps", "cache_ttl_sec"],
        },
    },
    {
        "name": "estimate_rewrap_blast_radius",
        "description": "Estimate record volume, batch count, and runtime when re-wrapping DEKs under a new KEK.",
        "input_schema": {
            "type": "object",
            "properties": {
                "wrapped_dek_count": {"type": "integer"},
                "records_per_dek": {"type": "number"},
                "rewraps_per_sec": {"type": "number"},
                "batch_size": {"type": "integer"},
            },
            "required": ["wrapped_dek_count", "rewraps_per_sec"],
        },
    },
    {
        "name": "validate_key_transition",
        "description": "Validate a KMS key lifecycle state transition and deletion-window safeguards.",
        "input_schema": {
            "type": "object",
            "properties": {
                "current_state": {"type": "string"},
                "target_state": {"type": "string"},
                "pending_deletion_days": {"type": "integer"},
                "has_active_ciphertexts": {"type": "boolean"},
            },
            "required": ["current_state", "target_state"],
        },
    },
    {
        "name": "audit_kms_key_policy",
        "description": "Audit KMS key metadata dict for algorithm strength, rotation cadence, and safety flags.",
        "input_schema": {
            "type": "object",
            "properties": {
                "keys": {"type": "array", "items": {"type": "object"}},
                "max_rotation_days": {"type": "integer"},
            },
            "required": ["keys"],
        },
    },
    {
        "name": "plan_rotation_cadence",
        "description": "Recommend KEK and DEK rotation intervals balancing exposure window and re-wrap overhead.",
        "input_schema": {
            "type": "object",
            "properties": {
                "data_sensitivity": {"type": "string"},
                "wrapped_dek_count": {"type": "integer"},
                "compliance_max_days": {"type": "integer"},
            },
            "required": ["data_sensitivity"],
        },
    },
]


def simulate_dek_cache(args: dict[str, Any]) -> dict[str, Any]:
    rps = float(args.get("encrypt_rps", 0.0))
    ttl = float(args.get("cache_ttl_sec", 0.0))
    max_msgs = int(args.get("max_messages_per_dek", 1000))
    cost_per_10k = float(args.get("cost_per_10k_calls", 0.03))
    if rps <= 0 or ttl <= 0 or max_msgs < 1:
        raise ValueError("'encrypt_rps' and 'cache_ttl_sec' must be > 0, 'max_messages_per_dek' >= 1.")

    msgs_per_ttl = rps * ttl
    effective_msgs_per_dek = min(msgs_per_ttl, float(max_msgs))
    limiting_factor = "max_messages" if max_msgs < msgs_per_ttl else "ttl"

    uncached_calls_per_hr = rps * 3600.0
    cached_calls_per_hr = uncached_calls_per_hr / effective_msgs_per_dek
    hit_ratio = 1.0 - (cached_calls_per_hr / uncached_calls_per_hr)
    monthly_uncached_cost = (uncached_calls_per_hr * 730.0 / 10000.0) * cost_per_10k
    monthly_cached_cost = (cached_calls_per_hr * 730.0 / 10000.0) * cost_per_10k

    return {
        "encrypt_rps": rps,
        "cache_ttl_sec": ttl,
        "max_messages_per_dek": max_msgs,
        "limiting_factor": limiting_factor,
        "effective_messages_per_dek": round(effective_msgs_per_dek, 2),
        "kms_calls_per_hour_cached": round(cached_calls_per_hr, 2),
        "kms_calls_per_hour_uncached": round(uncached_calls_per_hr, 2),
        "cache_hit_ratio": round(hit_ratio, 6),
        "monthly_savings_usd": round(monthly_uncached_cost - monthly_cached_cost, 2),
        "monthly_cached_cost_usd": round(monthly_cached_cost, 2),
    }


def estimate_rewrap_blast_radius(args: dict[str, Any]) -> dict[str, Any]:
    deks = int(args.get("wrapped_dek_count", 0))
    rate = float(args.get("rewraps_per_sec", 0.0))
    records_per_dek = float(args.get("records_per_dek", 1.0))
    batch_size = max(1, int(args.get("batch_size", 1000)))
    if deks < 0 or rate <= 0:
        raise ValueError("'wrapped_dek_count' must be >= 0 and 'rewraps_per_sec' > 0.")

    duration_sec = deks / rate
    batches = int(math.ceil(deks / batch_size)) if deks else 0
    total_records = int(math.ceil(deks * max(0.0, records_per_dek)))
    if deks >= 100000:
        tier = "high"
    elif deks >= 10000:
        tier = "medium"
    else:
        tier = "low"

    return {
        "wrapped_dek_count": deks,
        "estimated_records_affected": total_records,
        "batch_size": batch_size,
        "batch_count": batches,
        "estimated_duration_sec": round(duration_sec, 2),
        "estimated_duration_min": round(duration_sec / 60.0, 2),
        "blast_radius_tier": tier,
        "re_encrypts_data_payload": False,
    }


def validate_key_transition(args: dict[str, Any]) -> dict[str, Any]:
    curr = str(args.get("current_state") or "").strip().lower()
    tgt = str(args.get("target_state") or "").strip().lower()
    wait_days = int(args.get("pending_deletion_days", 30))
    active_ct = bool(args.get("has_active_ciphertexts", False))

    if curr not in ALLOWED_TRANSITIONS:
        raise ValueError(f"Unknown current_state '{curr}'.")
    if tgt not in ALLOWED_TRANSITIONS:
        raise ValueError(f"Unknown target_state '{tgt}'.")

    warnings: list[str] = []
    reasons: list[str] = []
    allowed = tgt in ALLOWED_TRANSITIONS[curr]
    if not allowed:
        reasons.append(f"Transition '{curr}' -> '{tgt}' is not permitted by lifecycle policy.")
    if tgt == "pending_deletion":
        if wait_days < 7:
            allowed = False
            reasons.append("Deletion waiting window must be at least 7 days.")
        elif wait_days < 30:
            warnings.append("Recommend >= 30 days pending deletion window for production keys.")
        if active_ct:
            warnings.append("Active ciphertexts exist; verify re-wrap or backup before deletion.")
    if tgt == "disabled" and active_ct:
        warnings.append("Disabling a key with active ciphertexts will block decryption.")

    return {
        "current_state": curr,
        "target_state": tgt,
        "allowed": allowed,
        "valid_next_states": sorted(ALLOWED_TRANSITIONS[curr]),
        "reasons": reasons,
        "warnings": warnings,
    }


def audit_kms_key_policy(args: dict[str, Any]) -> dict[str, Any]:
    keys = args.get("keys")
    if not isinstance(keys, list):
        raise ValueError("'keys' must be a list of metadata objects.")
    max_rot_days = int(args.get("max_rotation_days", 365))

    findings: list[dict[str, Any]] = []
    for idx, key in enumerate(keys):
        if not isinstance(key, dict):
            continue
        kid = str(key.get("id") or f"key-{idx + 1}")
        alg = str(key.get("algorithm") or "").strip().lower()
        if alg not in APPROVED_ALGS:
            findings.append({"key_id": kid, "code": "UNAPPROVED_ALGORITHM", "severity": "critical", "message": f"Algorithm '{alg}' not in approved AEAD/wrap set."})
        if not key.get("auto_rotation", False):
            findings.append({"key_id": kid, "code": "ROTATION_DISABLED", "severity": "high", "message": "Automatic key rotation is disabled."})
        rot_days = key.get("rotation_days")
        if isinstance(rot_days, (int, float)) and rot_days > max_rot_days:
            findings.append({"key_id": kid, "code": "ROTATION_OVERDUE", "severity": "medium", "message": f"Rotation interval {rot_days}d exceeds {max_rot_days}d cap."})
        if key.get("deletion_protection", True) is False:
            findings.append({"key_id": kid, "code": "NO_DELETION_PROTECTION", "severity": "high", "message": "Key lacks deletion protection."})
        if key.get("min_deletion_window_days", 30) < 7:
            findings.append({"key_id": kid, "code": "SHORT_DELETION_WINDOW", "severity": "high", "message": "Deletion waiting period < 7 days."})

    high_or_crit = sum(1 for f in findings if f["severity"] in ("critical", "high"))
    return {
        "key_count": len(keys),
        "finding_count": len(findings),
        "high_or_critical_count": high_or_crit,
        "compliant": high_or_crit == 0,
        "findings": findings,
    }


def plan_rotation_cadence(args: dict[str, Any]) -> dict[str, Any]:
    sens = str(args.get("data_sensitivity") or "").strip().lower()
    deks = max(0, int(args.get("wrapped_dek_count", 10000)))
    comp_cap = args.get("compliance_max_days")

    presets = {
        "critical": {"kek_days": 90, "dek_ttl_sec": 60, "max_msgs": 250},
        "high": {"kek_days": 180, "dek_ttl_sec": 300, "max_msgs": 1000},
        "medium": {"kek_days": 365, "dek_ttl_sec": 900, "max_msgs": 5000},
        "low": {"kek_days": 365, "dek_ttl_sec": 1800, "max_msgs": 10000},
    }
    if sens not in presets:
        raise ValueError(f"Unknown data_sensitivity '{sens}'. Expected one of {sorted(presets)}.")
    cfg = dict(presets[sens])
    if isinstance(comp_cap, (int, float)) and comp_cap > 0:
        cfg["kek_days"] = min(cfg["kek_days"], int(comp_cap))

    return {
        "data_sensitivity": sens,
        "recommended_kek_rotation_days": cfg["kek_days"],
        "recommended_dek_cache_ttl_sec": cfg["dek_ttl_sec"],
        "recommended_max_messages_per_dek": cfg["max_msgs"],
        "rewrap_strategy": "lazy_on_read_plus_backfill" if deks >= 50000 else "scheduled_batch_rewrap",
        "wrapped_dek_count": deks,
    }


_HANDLERS = {
    "simulate_dek_cache": simulate_dek_cache,
    "estimate_rewrap_blast_radius": estimate_rewrap_blast_radius,
    "validate_key_transition": validate_key_transition,
    "audit_kms_key_policy": audit_kms_key_policy,
    "plan_rotation_cadence": plan_rotation_cadence,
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
    parser = argparse.ArgumentParser(description="KMS envelope encryption and rotation simulator CLI.")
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
