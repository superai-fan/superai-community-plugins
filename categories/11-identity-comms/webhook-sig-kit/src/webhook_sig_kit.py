"""Pure-stdlib offline webhook HMAC signing, verification, rotation, and vector kit."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import re
import sys
import time
from typing import Any

PLUGIN_ID = "superai-webhook-sig-kit"

_SUPPORTED_ALGS: dict[str, Any] = {
    "sha256": hashlib.sha256,
    "sha512": hashlib.sha512,
}
_EXPECTED_HEX_LEN = {"sha256": 64, "sha512": 128}
_SCHEMES = ("raw", "prefixed", "timestamped")
_HEX_RE = re.compile(r"^[0-9a-fA-F]+$")
_PREFIX_RE = re.compile(r"^([A-Za-z0-9_-]+)=([0-9a-fA-F]+)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sign_webhook",
        "description": "Sign a webhook payload using HMAC sha256/sha512 in raw, prefixed, or timestamped format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string"},
                "signing_key": {"type": "string"},
                "algorithm": {"type": "string", "enum": ["sha256", "sha512"]},
                "scheme": {"type": "string", "enum": ["raw", "prefixed", "timestamped"]},
                "timestamp": {"type": "integer"},
                "header_prefix": {"type": "string"},
            },
            "required": ["payload", "signing_key"],
        },
    },
    {
        "name": "verify_webhook",
        "description": "Verify a webhook signature in constant time with timestamp anti-replay window enforcement.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string"},
                "signature_header": {"type": "string"},
                "signing_key": {"type": "string"},
                "algorithm": {"type": "string", "enum": ["sha256", "sha512"]},
                "scheme": {"type": "string", "enum": ["auto", "raw", "prefixed", "timestamped"]},
                "now_timestamp": {"type": "integer"},
                "max_age_seconds": {"type": "integer"},
                "max_future_skew_seconds": {"type": "integer"},
                "timestamp_header": {"type": "string"},
            },
            "required": ["payload", "signature_header", "signing_key"],
        },
    },
    {
        "name": "verify_with_rotation",
        "description": "Verify a webhook signature against active and retiring signing keys during key rotation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string"},
                "signature_header": {"type": "string"},
                "keys": {"type": "array"},
                "algorithm": {"type": "string", "enum": ["sha256", "sha512"]},
                "scheme": {"type": "string", "enum": ["auto", "raw", "prefixed", "timestamped"]},
                "now_timestamp": {"type": "integer"},
                "max_age_seconds": {"type": "integer"},
                "max_future_skew_seconds": {"type": "integer"},
                "timestamp_header": {"type": "string"},
            },
            "required": ["payload", "signature_header", "keys"],
        },
    },
    {
        "name": "inspect_signature_header",
        "description": "Parse and lint a webhook signature header structure offline without the signing key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "signature_header": {"type": "string"},
            },
            "required": ["signature_header"],
        },
    },
    {
        "name": "generate_test_vectors",
        "description": "Generate canonical deterministic webhook HMAC test vectors for CI verification.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string"},
                "signing_key": {"type": "string"},
                "timestamp": {"type": "integer"},
                "algorithm": {"type": "string", "enum": ["sha256", "sha512"]},
                "max_age_seconds": {"type": "integer"},
            },
        },
    },
]


def _normalize_alg(algorithm: str) -> str:
    alg = (algorithm or "sha256").strip().lower()
    if alg not in _SUPPORTED_ALGS:
        raise ValueError(f"Unsupported algorithm '{algorithm}'; expected sha256 or sha512")
    return alg


def _compute_hmac(message: str, signing_key: str, algorithm: str) -> str:
    digest_fn = _SUPPORTED_ALGS[algorithm]
    return hmac.new(signing_key.encode("utf-8"), message.encode("utf-8"), digest_fn).hexdigest()


def _parse_timestamped_header(header: str) -> dict[str, Any]:
    timestamps: list[int] = []
    signatures: list[str] = []
    unknown_parts: list[str] = []
    bad_timestamps: list[str] = []
    for raw_part in header.split(","):
        part = raw_part.strip()
        if not part:
            continue
        if "=" not in part:
            unknown_parts.append(part)
            continue
        k, v = part.split("=", 1)
        key = k.strip().lower()
        val = v.strip()
        if key == "t":
            if val.isdigit():
                timestamps.append(int(val))
            else:
                bad_timestamps.append(val)
        elif key in ("v1", "v2"):
            signatures.append(val)
        else:
            unknown_parts.append(f"{key}={val}")
    return {
        "timestamps": timestamps,
        "signatures": signatures,
        "unknown_parts": unknown_parts,
        "bad_timestamps": bad_timestamps,
    }


def _detect_scheme(signature_header: str) -> str:
    stripped = signature_header.strip()
    if "," in stripped or stripped.lower().startswith("t="):
        return "timestamped"
    match = _PREFIX_RE.match(stripped)
    if match and match.group(1).lower() in ("sha256", "sha512", "v1"):
        return "prefixed"
    return "raw"


def _check_replay_window(
    timestamp: int,
    now_ts: int,
    max_age_seconds: int,
    max_future_skew_seconds: int,
) -> tuple[bool, int, str]:
    age = now_ts - timestamp
    if max_age_seconds >= 0 and age > max_age_seconds:
        return False, age, f"Timestamp expired (age={age}s > max_age={max_age_seconds}s)"
    if max_future_skew_seconds >= 0 and age < -max_future_skew_seconds:
        return False, age, f"Timestamp too far in future (skew={-age}s > max_future_skew={max_future_skew_seconds}s)"
    return True, age, "within_window"


def _parse_external_timestamp(timestamp_header: str | None) -> int | None:
    if timestamp_header is None:
        return None
    raw = str(timestamp_header).strip()
    if not raw.isdigit():
        raise ValueError(f"Invalid timestamp_header value: {timestamp_header!r}")
    return int(raw)


def sign_webhook(
    payload: str,
    signing_key: str,
    algorithm: str = "sha256",
    scheme: str = "timestamped",
    timestamp: int | None = None,
    header_prefix: str = "",
) -> dict[str, Any]:
    """Sign a webhook payload using HMAC sha256 or sha512."""
    if not isinstance(payload, str):
        raise ValueError("payload must be a string")
    if not isinstance(signing_key, str) or not signing_key:
        raise ValueError("signing_key must be a non-empty string")
    alg = _normalize_alg(algorithm)
    chosen_scheme = (scheme or "timestamped").strip().lower()
    if chosen_scheme not in _SCHEMES:
        raise ValueError(f"Unsupported scheme '{scheme}'; expected one of {_SCHEMES}")

    ts = int(time.time()) if timestamp is None else int(timestamp)
    if chosen_scheme == "timestamped":
        signed_message = f"{ts}.{payload}"
        digest = _compute_hmac(signed_message, signing_key, alg)
        sig_header = f"t={ts},v1={digest}"
        header_name = "X-Webhook-Signature"
    elif chosen_scheme == "prefixed":
        signed_message = payload
        digest = _compute_hmac(signed_message, signing_key, alg)
        prefix = header_prefix.strip() or alg
        sig_header = f"{prefix}={digest}"
        header_name = f"X-Signature-{alg.upper()}"
    else:
        signed_message = payload
        digest = _compute_hmac(signed_message, signing_key, alg)
        sig_header = digest
        header_name = "X-Signature"

    return {
        "algorithm": alg,
        "scheme": chosen_scheme,
        "timestamp": ts if chosen_scheme == "timestamped" else None,
        "digest": digest,
        "signature_header": sig_header,
        "recommended_header": header_name,
        "payload_bytes": len(payload.encode("utf-8")),
    }


def verify_webhook(
    payload: str,
    signature_header: str,
    signing_key: str,
    algorithm: str = "sha256",
    scheme: str = "auto",
    now_timestamp: int | None = None,
    max_age_seconds: int = 300,
    max_future_skew_seconds: int = 60,
    timestamp_header: str | None = None,
) -> dict[str, Any]:
    """Verify a webhook signature in constant time with optional anti-replay check."""
    if not isinstance(payload, str):
        raise ValueError("payload must be a string")
    if not isinstance(signature_header, str) or not signature_header.strip():
        raise ValueError("signature_header must be a non-empty string")
    if not isinstance(signing_key, str) or not signing_key:
        raise ValueError("signing_key must be a non-empty string")

    alg = _normalize_alg(algorithm)
    chosen = (scheme or "auto").strip().lower()
    if chosen == "auto":
        chosen = _detect_scheme(signature_header)
    if chosen not in _SCHEMES:
        raise ValueError(f"Unsupported scheme '{scheme}'")

    now_ts = int(time.time()) if now_timestamp is None else int(now_timestamp)
    ext_ts = _parse_external_timestamp(timestamp_header)
    header = signature_header.strip()

    if chosen == "timestamped":
        parsed = _parse_timestamped_header(header)
        if parsed["bad_timestamps"] or not parsed["timestamps"]:
            return {
                "valid": False,
                "reason": "missing_or_invalid_timestamp",
                "scheme": chosen,
                "algorithm": alg,
                "timestamp": None,
                "age_seconds": None,
                "matched_v1_index": None,
            }
        ts = parsed["timestamps"][0]
        if len(set(parsed["timestamps"])) > 1:
            return {
                "valid": False,
                "reason": "conflicting_timestamps",
                "scheme": chosen,
                "algorithm": alg,
                "timestamp": ts,
                "age_seconds": now_ts - ts,
                "matched_v1_index": None,
            }
        ok_win, age, win_reason = _check_replay_window(ts, now_ts, max_age_seconds, max_future_skew_seconds)
        if not ok_win:
            return {
                "valid": False,
                "reason": win_reason,
                "scheme": chosen,
                "algorithm": alg,
                "timestamp": ts,
                "age_seconds": age,
                "matched_v1_index": None,
            }
        if not parsed["signatures"]:
            return {
                "valid": False,
                "reason": "missing_v1_signature",
                "scheme": chosen,
                "algorithm": alg,
                "timestamp": ts,
                "age_seconds": age,
                "matched_v1_index": None,
            }
        expected = _compute_hmac(f"{ts}.{payload}", signing_key, alg)
        matched_idx: int | None = None
        for idx, candidate in enumerate(parsed["signatures"]):
            if hmac.compare_digest(expected, candidate.lower()) and matched_idx is None:
                matched_idx = idx
        return {
            "valid": matched_idx is not None,
            "reason": "ok" if matched_idx is not None else "signature_mismatch",
            "scheme": chosen,
            "algorithm": alg,
            "timestamp": ts,
            "age_seconds": age,
            "matched_v1_index": matched_idx,
        }

    age_val: int | None = None
    if ext_ts is not None:
        ok_win, age_val, win_reason = _check_replay_window(ext_ts, now_ts, max_age_seconds, max_future_skew_seconds)
        if not ok_win:
            return {
                "valid": False,
                "reason": win_reason,
                "scheme": chosen,
                "algorithm": alg,
                "timestamp": ext_ts,
                "age_seconds": age_val,
                "matched_v1_index": None,
            }

    candidate_hex = header
    if chosen == "prefixed":
        match = _PREFIX_RE.match(header)
        if not match:
            return {
                "valid": False,
                "reason": "malformed_prefixed_header",
                "scheme": chosen,
                "algorithm": alg,
                "timestamp": ext_ts,
                "age_seconds": age_val,
                "matched_v1_index": None,
            }
        prefix = match.group(1).lower()
        if prefix in _SUPPORTED_ALGS and prefix != alg:
            alg = prefix
        candidate_hex = match.group(2)

    if not _HEX_RE.match(candidate_hex):
        return {
            "valid": False,
            "reason": "non_hex_signature",
            "scheme": chosen,
            "algorithm": alg,
            "timestamp": ext_ts,
            "age_seconds": age_val,
            "matched_v1_index": None,
        }

    message = f"{ext_ts}.{payload}" if ext_ts is not None else payload
    expected = _compute_hmac(message, signing_key, alg)
    valid = hmac.compare_digest(expected, candidate_hex.lower())
    return {
        "valid": valid,
        "reason": "ok" if valid else "signature_mismatch",
        "scheme": chosen,
        "algorithm": alg,
        "timestamp": ext_ts,
        "age_seconds": age_val,
        "matched_v1_index": 0 if valid else None,
    }


def verify_with_rotation(
    payload: str,
    signature_header: str,
    keys: list[Any],
    algorithm: str = "sha256",
    scheme: str = "auto",
    now_timestamp: int | None = None,
    max_age_seconds: int = 300,
    max_future_skew_seconds: int = 60,
    timestamp_header: str | None = None,
) -> dict[str, Any]:
    """Verify a webhook signature against multiple keys to support zero-downtime rotation."""
    if not isinstance(keys, list) or not keys:
        raise ValueError("keys must be a non-empty list")

    matched_entry: dict[str, Any] | None = None
    last_reason = "no_eligible_keys"
    tried = 0
    skipped_revoked = 0

    for idx, entry in enumerate(keys):
        if isinstance(entry, str):
            key_id, key_val, status = f"key_{idx}", entry, "active"
        elif isinstance(entry, dict) and isinstance(entry.get("key"), str):
            key_id = str(entry.get("id", f"key_{idx}"))
            key_val = entry["key"]
            status = str(entry.get("status", "active")).lower()
        else:
            raise ValueError(f"Invalid key entry at index {idx}")

        if status == "revoked":
            skipped_revoked += 1
            continue
        if status not in ("active", "retiring"):
            raise ValueError(f"Unsupported key status '{status}' for {key_id}")
        if not key_val:
            continue

        tried += 1
        res = verify_webhook(
            payload=payload,
            signature_header=signature_header,
            signing_key=key_val,
            algorithm=algorithm,
            scheme=scheme,
            now_timestamp=now_timestamp,
            max_age_seconds=max_age_seconds,
            max_future_skew_seconds=max_future_skew_seconds,
            timestamp_header=timestamp_header,
        )
        last_reason = res["reason"]
        if res["valid"] and matched_entry is None:
            matched_entry = {
                "key_id": key_id,
                "status": status,
                "verification": res,
            }

    if matched_entry is None:
        return {
            "valid": False,
            "reason": last_reason,
            "matched_key_id": None,
            "matched_key_status": None,
            "rotation_warning": None,
            "keys_tried": tried,
            "skipped_revoked": skipped_revoked,
        }

    rot_warn = None
    if matched_entry["status"] == "retiring":
        rot_warn = f"Matched retiring key '{matched_entry['key_id']}'; update sender to active key"

    return {
        "valid": True,
        "reason": "ok",
        "matched_key_id": matched_entry["key_id"],
        "matched_key_status": matched_entry["status"],
        "rotation_warning": rot_warn,
        "keys_tried": tried,
        "skipped_revoked": skipped_revoked,
        "verification": matched_entry["verification"],
    }


def inspect_signature_header(signature_header: str) -> dict[str, Any]:
    """Parse and lint a webhook signature header structure without verifying the HMAC."""
    if not isinstance(signature_header, str) or not signature_header.strip():
        raise ValueError("signature_header must be a non-empty string")
    header = signature_header.strip()
    scheme = _detect_scheme(header)
    warnings: list[str] = []
    details: dict[str, Any] = {"scheme": scheme, "length": len(header)}

    if scheme == "timestamped":
        parsed = _parse_timestamped_header(header)
        details["timestamps"] = parsed["timestamps"]
        details["signature_count"] = len(parsed["signatures"])
        details["digest_lengths"] = [len(s) for s in parsed["signatures"]]
        details["unknown_parts"] = parsed["unknown_parts"]
        if not parsed["timestamps"]:
            warnings.append("Missing 't=' timestamp; replay protection unavailable")
        if len(set(parsed["timestamps"])) > 1:
            warnings.append("Conflicting multiple 't=' timestamp fields detected")
        if parsed["bad_timestamps"]:
            warnings.append(f"Non-numeric timestamp values: {parsed['bad_timestamps']}")
        if not parsed["signatures"]:
            warnings.append("Missing 'v1=' signature value")
        for idx, sig in enumerate(parsed["signatures"]):
            if not _HEX_RE.match(sig):
                warnings.append(f"Signature #{idx} contains non-hex characters")
            elif len(sig) == _EXPECTED_HEX_LEN["sha256"]:
                details.setdefault("inferred_algorithms", []).append("sha256")
            elif len(sig) == _EXPECTED_HEX_LEN["sha512"]:
                details.setdefault("inferred_algorithms", []).append("sha512")
            else:
                warnings.append(f"Signature #{idx} has unusual hex length {len(sig)}")
    elif scheme == "prefixed":
        match = _PREFIX_RE.match(header)
        if not match:
            warnings.append("Malformed prefixed signature header")
        else:
            prefix, digest = match.group(1).lower(), match.group(2)
            details["prefix"] = prefix
            details["digest_length"] = len(digest)
            if prefix in _EXPECTED_HEX_LEN and len(digest) != _EXPECTED_HEX_LEN[prefix]:
                warnings.append(f"Digest length {len(digest)} does not match {prefix} ({_EXPECTED_HEX_LEN[prefix]})")
            warnings.append("No embedded timestamp; pair with an external timestamp header for anti-replay")
    else:
        details["is_hex"] = bool(_HEX_RE.match(header))
        details["digest_length"] = len(header)
        if not details["is_hex"]:
            warnings.append("Raw header value is not hexadecimal")
        elif len(header) == 64:
            details["inferred_algorithms"] = ["sha256"]
        elif len(header) == 128:
            details["inferred_algorithms"] = ["sha512"]
        else:
            warnings.append(f"Unusual raw digest length {len(header)}")
        warnings.append("Raw scheme lacks algorithm label and timestamp anti-replay protection")

    return {"valid_structure": not any("Missing" in w or "Non-numeric" in w or "Malformed" in w or "non-hex" in w for w in warnings), "details": details, "warnings": warnings}


def generate_test_vectors(
    payload: str = '{"event":"ping","id":"evt_test_01"}',
    signing_key: str = "demo-signing-key-unit-test-only",
    timestamp: int = 1735200000,
    algorithm: str = "sha256",
    max_age_seconds: int = 300,
) -> dict[str, Any]:
    """Generate canonical deterministic webhook HMAC test vectors."""
    alg = _normalize_alg(algorithm)
    raw_sig = sign_webhook(payload, signing_key, algorithm=alg, scheme="raw", timestamp=timestamp)
    prefixed_sig = sign_webhook(payload, signing_key, algorithm=alg, scheme="prefixed", timestamp=timestamp)
    ts_sig = sign_webhook(payload, signing_key, algorithm=alg, scheme="timestamped", timestamp=timestamp)
    expired_ts = timestamp - max_age_seconds - 31
    expired_sig = sign_webhook(payload, signing_key, algorithm=alg, scheme="timestamped", timestamp=expired_ts)
    future_ts = timestamp + 180
    future_sig = sign_webhook(payload, signing_key, algorithm=alg, scheme="timestamped", timestamp=future_ts)
    tampered_payload = payload + " "
    wrong_key = signing_key + "-wrong"
    wrong_sig = sign_webhook(payload, wrong_key, algorithm=alg, scheme="timestamped", timestamp=timestamp)

    return {
        "algorithm": alg,
        "now_timestamp": timestamp,
        "max_age_seconds": max_age_seconds,
        "payload": payload,
        "vectors": [
            {"case": "valid_raw", "payload": payload, "signature_header": raw_sig["signature_header"], "expected_valid": True},
            {"case": "valid_prefixed", "payload": payload, "signature_header": prefixed_sig["signature_header"], "expected_valid": True},
            {"case": "valid_timestamped", "payload": payload, "signature_header": ts_sig["signature_header"], "expected_valid": True},
            {"case": "expired_replay", "payload": payload, "signature_header": expired_sig["signature_header"], "expected_valid": False},
            {"case": "future_skew", "payload": payload, "signature_header": future_sig["signature_header"], "expected_valid": False},
            {"case": "tampered_payload", "payload": tampered_payload, "signature_header": ts_sig["signature_header"], "expected_valid": False},
            {"case": "wrong_key", "payload": payload, "signature_header": wrong_sig["signature_header"], "expected_valid": False},
        ],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "sign_webhook":
            res = sign_webhook(
                payload=args["payload"],
                signing_key=args["signing_key"],
                algorithm=str(args.get("algorithm", "sha256")),
                scheme=str(args.get("scheme", "timestamped")),
                timestamp=args.get("timestamp"),
                header_prefix=str(args.get("header_prefix", "")),
            )
        elif tool_name == "verify_webhook":
            res = verify_webhook(
                payload=args["payload"],
                signature_header=args["signature_header"],
                signing_key=args["signing_key"],
                algorithm=str(args.get("algorithm", "sha256")),
                scheme=str(args.get("scheme", "auto")),
                now_timestamp=args.get("now_timestamp"),
                max_age_seconds=int(args.get("max_age_seconds", 300)),
                max_future_skew_seconds=int(args.get("max_future_skew_seconds", 60)),
                timestamp_header=args.get("timestamp_header"),
            )
        elif tool_name == "verify_with_rotation":
            res = verify_with_rotation(
                payload=args["payload"],
                signature_header=args["signature_header"],
                keys=args["keys"],
                algorithm=str(args.get("algorithm", "sha256")),
                scheme=str(args.get("scheme", "auto")),
                now_timestamp=args.get("now_timestamp"),
                max_age_seconds=int(args.get("max_age_seconds", 300)),
                max_future_skew_seconds=int(args.get("max_future_skew_seconds", 60)),
                timestamp_header=args.get("timestamp_header"),
            )
        elif tool_name == "inspect_signature_header":
            res = inspect_signature_header(args["signature_header"])
        elif tool_name == "generate_test_vectors":
            res = generate_test_vectors(
                payload=str(args.get("payload", '{"event":"ping","id":"evt_test_01"}')),
                signing_key=str(args.get("signing_key", "demo-signing-key-unit-test-only")),
                timestamp=int(args.get("timestamp", 1735200000)),
                algorithm=str(args.get("algorithm", "sha256")),
                max_age_seconds=int(args.get("max_age_seconds", 300)),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline webhook HMAC signature kit")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
