"""Zero-Downtime Webhook Secret Rotation Simulator (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-hmac-rot"

VALID_KEY_STATES = ("pending", "active", "draining", "retired")
DEFAULT_SKEW_SECONDS = 300
DEFAULT_HEADER_NAME = "X-Webhook-Signature-256"
DEFAULT_ENDPOINT = "https://hooks.example.org/events"


def _compute_digest(secret: str, timestamp: int, payload: str) -> str:
    canonical = f"{timestamp}.{payload}".encode("utf-8")
    digest = hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _parse_iso_or_epoch(value: int | float | str) -> int:
    if isinstance(value, bool):
        raise ValueError("Timestamp must be an integer epoch or ISO-8601 string.")
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip()
    if not text:
        raise ValueError("Timestamp string cannot be empty.")
    if text.lstrip("-").isdigit():
        return int(text)
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


def _format_utc(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalize_keyring(active_keys: list[dict[str, Any]]) -> list[dict[str, str]]:
    if not isinstance(active_keys, list) or not active_keys:
        raise ValueError("active_keys must be a non-empty list.")
    seen_ids: set[str] = set()
    normalized: list[dict[str, str]] = []
    for idx, entry in enumerate(active_keys):
        if not isinstance(entry, dict):
            raise ValueError(f"Keyring item at index {idx} must be an object.")
        key_id = str(entry.get("key_id", "")).strip()
        secret = str(entry.get("secret", ""))
        state = str(entry.get("state", "active")).strip().lower()
        if not key_id:
            raise ValueError(f"Keyring item at index {idx} is missing key_id.")
        if key_id in seen_ids:
            raise ValueError(f"Duplicate key_id detected: {key_id}")
        if not secret:
            raise ValueError(f"Key '{key_id}' must have a non-empty secret.")
        if state not in VALID_KEY_STATES:
            raise ValueError(
                f"Key '{key_id}' has invalid state '{state}'; expected one of {VALID_KEY_STATES}."
            )
        seen_ids.add(key_id)
        normalized.append({"key_id": key_id, "secret": secret, "state": state})
    return normalized


def _verify_against_keyring(
    payload: str,
    signed_timestamp: int,
    verify_timestamp: int,
    signature_header: str,
    keyring: list[dict[str, str]],
    max_skew_seconds: int = DEFAULT_SKEW_SECONDS,
) -> dict[str, Any]:
    skew = abs(verify_timestamp - signed_timestamp)
    if max_skew_seconds < 0:
        raise ValueError("max_skew_seconds must be non-negative.")
    if skew > max_skew_seconds:
        return {
            "accepted": False,
            "matched_key_id": None,
            "matched_state": None,
            "reason": "clock_skew_exceeded",
            "skew_seconds": skew,
        }
    candidates = [
        item for item in keyring if item["state"] in ("active", "draining")
    ]
    provided = [part.strip() for part in signature_header.split(",") if part.strip()]
    if not provided:
        return {
            "accepted": False,
            "matched_key_id": None,
            "matched_state": None,
            "reason": "missing_signature",
            "skew_seconds": skew,
        }
    for key in candidates:
        expected = _compute_digest(key["secret"], signed_timestamp, payload)
        for token in provided:
            if hmac.compare_digest(expected, token):
                return {
                    "accepted": True,
                    "matched_key_id": key["key_id"],
                    "matched_state": key["state"],
                    "reason": "signature_verified",
                    "skew_seconds": skew,
                }
    return {
        "accepted": False,
        "matched_key_id": None,
        "matched_state": None,
        "reason": "signature_mismatch",
        "skew_seconds": skew,
    }


def sign_webhook_probe(
    payload: str,
    timestamp: int | float | str,
    active_keys: list[dict[str, Any]],
    signing_key_id: str | None = None,
    verify_timestamp: int | float | str | None = None,
    max_skew_seconds: int = DEFAULT_SKEW_SECONDS,
    dual_sign_key_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Sign a webhook payload with one or more keys and verify against a keyring."""
    if not isinstance(payload, str):
        raise ValueError("payload must be a string.")
    keyring = _normalize_keyring(active_keys)
    signed_ts = _parse_iso_or_epoch(timestamp)
    verify_ts = signed_ts if verify_timestamp is None else _parse_iso_or_epoch(verify_timestamp)
    by_id = {item["key_id"]: item for item in keyring}

    if dual_sign_key_ids:
        chosen_ids = [str(k).strip() for k in dual_sign_key_ids if str(k).strip()]
    elif signing_key_id:
        chosen_ids = [signing_key_id.strip()]
    else:
        default_keys = [item["key_id"] for item in keyring if item["state"] == "active"]
        if not default_keys:
            raise ValueError("No active key available for signing.")
        chosen_ids = [default_keys[0]]

    signatures: list[dict[str, str]] = []
    for kid in chosen_ids:
        if kid not in by_id:
            raise ValueError(f"Unknown signing_key_id: {kid}")
        key_item = by_id[kid]
        signatures.append(
            {
                "key_id": kid,
                "state": key_item["state"],
                "signature": _compute_digest(key_item["secret"], signed_ts, payload),
            }
        )
    header_value = ", ".join(item["signature"] for item in signatures)
    verification = _verify_against_keyring(
        payload=payload,
        signed_timestamp=signed_ts,
        verify_timestamp=verify_ts,
        signature_header=header_value,
        keyring=keyring,
        max_skew_seconds=max_skew_seconds,
    )
    return {
        "header_name": DEFAULT_HEADER_NAME,
        "header_value": header_value,
        "signed_at_utc": _format_utc(signed_ts),
        "verified_at_utc": _format_utc(verify_ts),
        "signatures": signatures,
        "verification": verification,
    }


def _consumer_keyring_at(
    minute: int,
    dual_accept_minute: int,
    retire_old_minute: int,
    old_key: dict[str, str],
    new_key: dict[str, str],
) -> list[dict[str, str]]:
    if minute < dual_accept_minute:
        old_state, new_state = "active", "pending"
    elif minute < retire_old_minute:
        old_state, new_state = "draining", "active"
    else:
        old_state, new_state = "retired", "active"
    return [
        {**old_key, "state": old_state},
        {**new_key, "state": new_state},
    ]


def simulate_rotation_window(
    start_epoch: int | float | str,
    overlap_minutes: int,
    producer_switch_minute: int,
    consumers: list[dict[str, Any]],
    old_key_id: str = "k-v1",
    old_secret: str = "demo-legacy-key-2026",
    new_key_id: str = "k-v2",
    new_secret: str = "demo-next-key-2026",
    step_minutes: int = 10,
    horizon_minutes: int | None = None,
    dual_sign_window_minutes: int = 0,
    max_skew_seconds: int = DEFAULT_SKEW_SECONDS,
    delivery_lag_seconds: int = 0,
) -> dict[str, Any]:
    """Simulate accept/reject transitions across a dual-active webhook rotation."""
    if overlap_minutes < 0:
        raise ValueError("overlap_minutes must be non-negative.")
    if step_minutes <= 0:
        raise ValueError("step_minutes must be positive.")
    if not old_key_id or not new_key_id or old_key_id == new_key_id:
        raise ValueError("old_key_id and new_key_id must be distinct non-empty strings.")
    if not old_secret or not new_secret:
        raise ValueError("old_secret and new_secret must be non-empty.")
    if not isinstance(consumers, list) or not consumers:
        raise ValueError("consumers must be a non-empty list.")
    if delivery_lag_seconds < 0:
        raise ValueError("delivery_lag_seconds must be non-negative.")

    base_ts = _parse_iso_or_epoch(start_epoch)
    parsed_consumers: list[dict[str, Any]] = []
    max_retire = producer_switch_minute + overlap_minutes
    for idx, item in enumerate(consumers):
        if not isinstance(item, dict):
            raise ValueError(f"Consumer entry {idx} must be an object.")
        name = str(item.get("name", f"consumer-{idx + 1}")).strip()
        dual_min = int(item.get("dual_accept_minute", 0))
        retire_min = int(item.get("retire_old_minute", producer_switch_minute + overlap_minutes))
        if retire_min < dual_min:
            raise ValueError(f"Consumer '{name}' cannot retire old key before dual_accept_minute.")
        parsed_consumers.append(
            {
                "name": name,
                "dual_accept_minute": dual_min,
                "retire_old_minute": retire_min,
            }
        )
        max_retire = max(max_retire, retire_min)

    end_minute = horizon_minutes if horizon_minutes is not None else max_retire + step_minutes
    if end_minute < 0:
        raise ValueError("horizon_minutes must be non-negative.")

    old_key = {"key_id": old_key_id, "secret": old_secret}
    new_key = {"key_id": new_key_id, "secret": new_secret}
    sample_payload = json.dumps({"event": "rotation.probe", "source": DEFAULT_ENDPOINT}, sort_keys=True)

    checkpoints = list(range(0, end_minute + 1, step_minutes))
    if checkpoints[-1] != end_minute:
        checkpoints.append(end_minute)

    failures: list[dict[str, Any]] = []
    transitions: list[dict[str, Any]] = []
    total_checks = 0
    accepted_checks = 0

    for consumer in parsed_consumers:
        prev_status: bool | None = None
        for minute in checkpoints:
            ts = base_ts + minute * 60
            verify_ts = ts + delivery_lag_seconds
            in_dual_sign = (
                dual_sign_window_minutes > 0
                and producer_switch_minute <= minute < producer_switch_minute + dual_sign_window_minutes
            )
            if minute < producer_switch_minute:
                active_sign_keys = [old_key]
            elif in_dual_sign:
                active_sign_keys = [old_key, new_key]
            else:
                active_sign_keys = [new_key]

            header = ", ".join(
                _compute_digest(k["secret"], ts, sample_payload) for k in active_sign_keys
            )
            ring = _consumer_keyring_at(
                minute,
                consumer["dual_accept_minute"],
                consumer["retire_old_minute"],
                old_key,
                new_key,
            )
            verdict = _verify_against_keyring(
                sample_payload,
                ts,
                verify_ts,
                header,
                ring,
                max_skew_seconds=max_skew_seconds,
            )
            total_checks += 1
            if verdict["accepted"]:
                accepted_checks += 1
            else:
                failures.append(
                    {
                        "consumer": consumer["name"],
                        "minute": minute,
                        "timestamp_utc": _format_utc(ts),
                        "signing_keys": [k["key_id"] for k in active_sign_keys],
                        "reason": verdict["reason"],
                    }
                )
            if prev_status is not None and prev_status != verdict["accepted"]:
                transitions.append(
                    {
                        "consumer": consumer["name"],
                        "minute": minute,
                        "from_accepted": prev_status,
                        "to_accepted": verdict["accepted"],
                        "reason": verdict["reason"],
                    }
                )
            prev_status = verdict["accepted"]

    consumer_risks: list[dict[str, Any]] = []
    for consumer in parsed_consumers:
        gap_before_switch = consumer["dual_accept_minute"] - producer_switch_minute
        margin_after_switch = consumer["retire_old_minute"] - producer_switch_minute
        consumer_risks.append(
            {
                "name": consumer["name"],
                "dual_accept_lead_minutes": -gap_before_switch,
                "post_switch_old_key_retention_minutes": margin_after_switch,
                "safe": gap_before_switch <= 0 and margin_after_switch >= overlap_minutes,
            }
        )

    pass_rate = round((accepted_checks / total_checks) * 100.0, 2) if total_checks else 0.0
    zero_downtime = len(failures) == 0
    return {
        "zero_downtime": zero_downtime,
        "total_checks": total_checks,
        "accepted_checks": accepted_checks,
        "rejected_checks": len(failures),
        "acceptance_rate_pct": pass_rate,
        "producer_switch_minute": producer_switch_minute,
        "overlap_minutes": overlap_minutes,
        "delivery_lag_seconds": delivery_lag_seconds,
        "max_skew_seconds": max_skew_seconds,
        "failures": failures,
        "transitions": transitions,
        "consumer_risks": consumer_risks,
    }


def audit_cutover_readiness(
    consumers: list[dict[str, Any]],
    producer_switched: bool,
    elapsed_since_switch_minutes: int,
    required_overlap_minutes: int = 60,
    max_skew_seconds: int = DEFAULT_SKEW_SECONDS,
    inflight_retries_pending: int = 0,
) -> dict[str, Any]:
    """Evaluate whether a legacy webhook key can be safely retired."""
    if not isinstance(consumers, list) or not consumers:
        raise ValueError("consumers must be a non-empty list.")
    if elapsed_since_switch_minutes < 0 or required_overlap_minutes < 0:
        raise ValueError("Minute thresholds must be non-negative.")
    if inflight_retries_pending < 0:
        raise ValueError("inflight_retries_pending must be non-negative.")

    blockers: list[str] = []
    warnings: list[str] = []
    ready_count = 0
    for idx, consumer in enumerate(consumers):
        name = str(consumer.get("name", f"consumer-{idx + 1}")).strip()
        accepts_new = bool(consumer.get("accepts_new_key", False))
        error_rate_pct = float(consumer.get("signature_error_rate_pct", 0.0))
        if not accepts_new:
            blockers.append(f"Consumer '{name}' has not deployed the new signing key.")
        elif error_rate_pct > 0.0:
            blockers.append(
                f"Consumer '{name}' still reports {error_rate_pct:.2f}% signature errors."
            )
        else:
            ready_count += 1

    if not producer_switched:
        blockers.append("Producer has not switched primary signing to the new key.")
    if producer_switched and elapsed_since_switch_minutes < required_overlap_minutes:
        remaining = required_overlap_minutes - elapsed_since_switch_minutes
        blockers.append(f"Overlap soak incomplete: {remaining} minute(s) remaining.")
    if inflight_retries_pending > 0:
        blockers.append(
            f"{inflight_retries_pending} in-flight retry deliveries may still carry the legacy signature."
        )
    if max_skew_seconds > 600:
        warnings.append(
            f"Clock-skew tolerance ({max_skew_seconds}s) exceeds recommended 600s replay bound."
        )
    elif max_skew_seconds < 60:
        warnings.append(
            f"Tight clock-skew tolerance ({max_skew_seconds}s) may drop legitimate delayed webhooks."
        )

    score = 100
    score -= min(60, len(blockers) * 20)
    score -= min(20, len(warnings) * 10)
    score = max(0, score)

    if blockers:
        recommendation = "hold_legacy_key"
    elif warnings:
        recommendation = "retire_with_monitoring"
    else:
        recommendation = "safe_to_retire"

    return {
        "safe_to_retire": len(blockers) == 0,
        "recommendation": recommendation,
        "readiness_score": score,
        "consumers_ready": ready_count,
        "consumers_total": len(consumers),
        "blockers": blockers,
        "warnings": warnings,
    }


def generate_rotation_runbook(
    service_name: str,
    old_key_id: str,
    new_key_id: str,
    start_epoch: int | float | str,
    overlap_minutes: int = 120,
    endpoint_url: str = DEFAULT_ENDPOINT,
    rollback_sla_minutes: int = 10,
) -> dict[str, Any]:
    """Generate a bilingual zero-downtime webhook key rotation checklist."""
    if not service_name.strip():
        raise ValueError("service_name cannot be empty.")
    if not old_key_id.strip() or not new_key_id.strip() or old_key_id == new_key_id:
        raise ValueError("old_key_id and new_key_id must be distinct non-empty strings.")
    if overlap_minutes < 15:
        raise ValueError("overlap_minutes must be at least 15 minutes for safe rollout.")
    start_ts = _parse_iso_or_epoch(start_epoch)
    start_dt = datetime.fromtimestamp(start_ts, tz=timezone.utc)
    switch_dt = start_dt + timedelta(minutes=30)
    retire_dt = switch_dt + timedelta(minutes=overlap_minutes)

    steps = [
        {
            "phase": "1_stage_new_key",
            "at_utc": start_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "action": f"Add {new_key_id} to all consumers in dual-accept mode alongside {old_key_id}.",
            "verification": "Confirm 100% consumer readiness before producer cutover.",
        },
        {
            "phase": "2_producer_cutover",
            "at_utc": switch_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "action": f"Switch producer signing for {service_name} ({endpoint_url}) to {new_key_id}.",
            "verification": "Verify signature error rate remains 0.00% across all endpoints.",
        },
        {
            "phase": "3_overlap_soak",
            "at_utc": f"{switch_dt.strftime('%Y-%m-%dT%H:%M:%SZ')} -> {retire_dt.strftime('%Y-%m-%dT%H:%M:%SZ')}",
            "action": f"Maintain {old_key_id} in draining state for {overlap_minutes}m to absorb retries.",
            "verification": "Drain DLQ and confirm zero in-flight deliveries signed with legacy key.",
        },
        {
            "phase": "4_retire_legacy_key",
            "at_utc": retire_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "action": f"Revoke {old_key_id} from consumers and archive rotation audit metadata.",
            "verification": "Run one final negative probe ensuring old signatures are rejected.",
        },
    ]

    lines = [
        f"# Webhook HMAC Rotation Runbook: {service_name}",
        "",
        f"- **Endpoint**: `{endpoint_url}`",
        f"- **Transition**: `{old_key_id}` -> `{new_key_id}`",
        f"- **Overlap Window**: {overlap_minutes} minutes",
        f"- **Rollback SLA**: {rollback_sla_minutes} minutes",
        "",
        "## Execution Checklist",
        "",
    ]
    for step in steps:
        lines.append(f"- [ ] **{step['phase']}** (`{step['at_utc']}`): {step['action']}")
        lines.append(f"  - Verify: {step['verification']}")
    lines.extend(
        [
            "",
            "## Rollback Procedure",
            "",
            f"1. Re-promote `{old_key_id}` to `active` on the producer within {rollback_sla_minutes}m.",
            f"2. Keep `{new_key_id}` in `draining` mode so delayed events remain verifiable.",
            "3. Inspect signature mismatch reason codes (`clock_skew_exceeded` vs `signature_mismatch`).",
        ]
    )
    return {
        "service_name": service_name,
        "endpoint_url": endpoint_url,
        "old_key_id": old_key_id,
        "new_key_id": new_key_id,
        "steps": steps,
        "markdown": "\n".join(lines),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sign_webhook_probe",
        "description": "Compute timestamped HMAC-SHA256 webhook signatures and verify against a dual-active keyring.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string"},
                "timestamp": {"type": ["integer", "string"]},
                "active_keys": {"type": "array", "items": {"type": "object"}},
                "signing_key_id": {"type": "string"},
                "verify_timestamp": {"type": ["integer", "string"]},
                "max_skew_seconds": {"type": "integer", "default": 300},
                "dual_sign_key_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["payload", "timestamp", "active_keys"],
        },
    },
    {
        "name": "simulate_rotation_window",
        "description": "Simulate overlapping producer/consumer secret rollouts and detect accept/reject transitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start_epoch": {"type": ["integer", "string"]},
                "overlap_minutes": {"type": "integer"},
                "producer_switch_minute": {"type": "integer"},
                "consumers": {"type": "array", "items": {"type": "object"}},
                "old_key_id": {"type": "string", "default": "k-v1"},
                "old_secret": {"type": "string"},
                "new_key_id": {"type": "string", "default": "k-v2"},
                "new_secret": {"type": "string"},
                "step_minutes": {"type": "integer", "default": 10},
                "horizon_minutes": {"type": "integer"},
                "dual_sign_window_minutes": {"type": "integer", "default": 0},
                "max_skew_seconds": {"type": "integer", "default": 300},
                "delivery_lag_seconds": {"type": "integer", "default": 0},
            },
            "required": ["start_epoch", "overlap_minutes", "producer_switch_minute", "consumers"],
        },
    },
    {
        "name": "audit_cutover_readiness",
        "description": "Assess whether a legacy webhook HMAC key can be safely retired without dropping events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "consumers": {"type": "array", "items": {"type": "object"}},
                "producer_switched": {"type": "boolean"},
                "elapsed_since_switch_minutes": {"type": "integer"},
                "required_overlap_minutes": {"type": "integer", "default": 60},
                "max_skew_seconds": {"type": "integer", "default": 300},
                "inflight_retries_pending": {"type": "integer", "default": 0},
            },
            "required": ["consumers", "producer_switched", "elapsed_since_switch_minutes"],
        },
    },
    {
        "name": "generate_rotation_runbook",
        "description": "Render a phased zero-downtime webhook HMAC rotation checklist and rollback plan in Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service_name": {"type": "string"},
                "old_key_id": {"type": "string"},
                "new_key_id": {"type": "string"},
                "start_epoch": {"type": ["integer", "string"]},
                "overlap_minutes": {"type": "integer", "default": 120},
                "endpoint_url": {"type": "string", "default": "https://hooks.example.org/events"},
                "rollback_sla_minutes": {"type": "integer", "default": 10},
            },
            "required": ["service_name", "old_key_id", "new_key_id", "start_epoch"],
        },
    },
]

TOOL_HANDLERS = {
    "sign_webhook_probe": sign_webhook_probe,
    "simulate_rotation_window": simulate_rotation_window,
    "audit_cutover_readiness": audit_cutover_readiness,
    "generate_rotation_runbook": generate_rotation_runbook,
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
    parser = argparse.ArgumentParser(description="Zero-Downtime Webhook Secret Rotation Sim CLI")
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
