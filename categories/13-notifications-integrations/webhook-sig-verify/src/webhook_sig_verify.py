"""Webhook Signature & Replay Guard Kit (superai-webhook-sig-verify).

Pure Python 3.12 standard-library module for HMAC-SHA256 timestamped webhook
signing, constant-time verification with dual-secret rotation, replay-nonce
window checks, and deterministic HTTP header canonicalization.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import hmac
import json
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-sig-verify"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sign_webhook_payload",
        "description": "Compute an HMAC-SHA256 timestamped webhook signature header with optional nonce and canonical header hash.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string"},
                "secret": {"type": "string"},
                "timestamp": {"type": ["string", "integer"]},
                "nonce": {"type": "string", "default": ""},
                "headers": {"type": "object", "default": {}},
                "signed_headers": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["payload", "secret", "timestamp"],
        },
    },
    {
        "name": "verify_webhook_signature",
        "description": "Verify an HMAC-SHA256 webhook signature header against one or more secrets with timestamp skew tolerance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string"},
                "signature_header": {"type": "string"},
                "secrets": {"type": "array", "items": {"type": "string"}},
                "now": {"type": ["string", "integer"]},
                "tolerance_seconds": {"type": "number", "minimum": 0, "default": 300.0},
                "headers": {"type": "object", "default": {}},
                "signed_headers": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["payload", "signature_header", "secrets", "now"],
        },
    },
    {
        "name": "check_replay_nonces",
        "description": "Evaluate delivery nonces and timestamps against a sliding replay-guard window to catch duplicates and stale messages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deliveries": {"type": "array", "items": {"type": "object"}},
                "now": {"type": ["string", "integer"]},
                "window_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 300.0},
            },
            "required": ["deliveries", "now"],
        },
    },
    {
        "name": "canonicalize_headers",
        "description": "Normalize and deterministically digest HTTP headers for proxy-safe webhook signing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "object"},
                "signed_headers": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["headers"],
        },
    },
]


def _to_epoch_seconds(raw: str | int | float, field_name: str = "timestamp") -> int:
    if isinstance(raw, bool):
        raise ValueError(f"{field_name} cannot be a boolean")
    if isinstance(raw, (int, float)):
        return int(raw)
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"{field_name} must be a non-empty timestamp")
    if text.isdigit():
        return int(text)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid timestamp for {field_name}: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.astimezone(timezone.utc).timestamp())


def canonicalize_headers(
    headers: dict[str, Any],
    signed_headers: list[str] | None = None,
) -> dict[str, Any]:
    """Normalize HTTP headers and produce a deterministic SHA-256 digest."""
    if not isinstance(headers, dict):
        raise ValueError("headers must be a mapping")

    norm: dict[str, str] = {}
    for k, v in headers.items():
        key = str(k).strip().lower()
        if not key:
            continue
        if isinstance(v, list):
            val = ",".join(" ".join(str(x).split()) for x in v)
        else:
            val = " ".join(str(v).split())
        if key in norm:
            norm[key] = f"{norm[key]},{val}"
        else:
            norm[key] = val

    if signed_headers:
        selected_keys = sorted({str(k).strip().lower() for k in signed_headers if str(k).strip()})
    else:
        selected_keys = sorted(norm.keys())

    canonical_lines = [f"{k}:{norm.get(k, '')}" for k in selected_keys]
    canonical_text = "\n".join(canonical_lines)
    digest = hashlib.sha256(canonical_text.encode("utf-8")).hexdigest()
    return {
        "header_count": len(selected_keys),
        "signed_headers": selected_keys,
        "canonical_text": canonical_text,
        "headers_sha256": digest,
    }


def _build_signing_string(
    payload: str,
    ts_epoch: int,
    nonce: str,
    headers_digest: str,
) -> str:
    parts = [str(ts_epoch)]
    if nonce:
        parts.append(nonce)
    if headers_digest:
        parts.append(headers_digest)
    parts.append(payload)
    return ".".join(parts)


def sign_webhook_payload(
    payload: str,
    secret: str,
    timestamp: str | int,
    nonce: str = "",
    headers: dict[str, Any] | None = None,
    signed_headers: list[str] | None = None,
) -> dict[str, Any]:
    """Sign a webhook payload using HMAC-SHA256 with timestamp binding."""
    if not isinstance(payload, str):
        raise ValueError("payload must be a string")
    key = str(secret or "")
    if not key:
        raise ValueError("secret must be non-empty")
    ts_epoch = _to_epoch_seconds(timestamp, "timestamp")
    clean_nonce = str(nonce or "").strip()

    hdr_digest = ""
    hdr_keys: list[str] = []
    if headers and signed_headers:
        canon = canonicalize_headers(headers, signed_headers)
        hdr_digest = canon["headers_sha256"]
        hdr_keys = canon["signed_headers"]

    signed_content = _build_signing_string(payload, ts_epoch, clean_nonce, hdr_digest)
    sig = hmac.new(key.encode("utf-8"), signed_content.encode("utf-8"), hashlib.sha256).hexdigest()

    header_parts = [f"t={ts_epoch}", f"v1={sig}"]
    if clean_nonce:
        header_parts.append(f"n={clean_nonce}")
    if hdr_keys:
        header_parts.append(f"h={';'.join(hdr_keys)}")

    return {
        "algorithm": "HMAC-SHA256",
        "timestamp": ts_epoch,
        "nonce": clean_nonce,
        "signed_headers": hdr_keys,
        "signature": sig,
        "signature_header": ",".join(header_parts),
    }


def _parse_sig_header(header: str) -> dict[str, Any]:
    text = str(header or "").strip()
    if not text:
        raise ValueError("signature_header must be non-empty")
    ts_val: int | None = None
    sigs: list[str] = []
    nonce = ""
    hdr_keys: list[str] = []
    for part in text.split(","):
        piece = part.strip()
        if "=" not in piece:
            continue
        k, v = piece.split("=", 1)
        k = k.strip().lower()
        v = v.strip()
        if k == "t":
            ts_val = _to_epoch_seconds(v, "signature_header.t")
        elif k == "v1":
            if v:
                sigs.append(v.lower())
        elif k == "n":
            nonce = v
        elif k == "h" and v:
            hdr_keys = [item.strip().lower() for item in v.split(";") if item.strip()]
    if ts_val is None or not sigs:
        raise ValueError("signature_header must contain both 't=' and 'v1=' fields")
    return {"timestamp": ts_val, "signatures": sigs, "nonce": nonce, "signed_headers": hdr_keys}


def verify_webhook_signature(
    payload: str,
    signature_header: str,
    secrets: list[str],
    now: str | int,
    tolerance_seconds: float = 300.0,
    headers: dict[str, Any] | None = None,
    signed_headers: list[str] | None = None,
) -> dict[str, Any]:
    """Verify an HMAC-SHA256 webhook signature across rotating secrets."""
    if not isinstance(secrets, list) or not secrets:
        raise ValueError("secrets must be a non-empty list")
    tol = float(tolerance_seconds)
    if tol < 0:
        raise ValueError("tolerance_seconds must be non-negative")

    parsed = _parse_sig_header(signature_header)
    now_epoch = _to_epoch_seconds(now, "now")
    skew = now_epoch - parsed["timestamp"]
    abs_skew = abs(skew)

    if abs_skew > tol:
        return {
            "valid": False,
            "reason": f"timestamp_skew_exceeded ({skew}s outside +/-{int(tol)}s)",
            "timestamp": parsed["timestamp"],
            "skew_seconds": skew,
            "matched_secret_index": None,
            "nonce": parsed["nonce"],
        }

    eff_headers_keys = signed_headers if signed_headers is not None else parsed["signed_headers"]
    hdr_digest = ""
    if eff_headers_keys:
        canon = canonicalize_headers(headers or {}, eff_headers_keys)
        hdr_digest = canon["headers_sha256"]

    signed_content = _build_signing_string(payload, parsed["timestamp"], parsed["nonce"], hdr_digest)
    content_bytes = signed_content.encode("utf-8")

    matched_idx: int | None = None
    for idx, secret in enumerate(secrets):
        sec_str = str(secret or "")
        if not sec_str:
            continue
        expected = hmac.new(sec_str.encode("utf-8"), content_bytes, hashlib.sha256).hexdigest()
        for candidate in parsed["signatures"]:
            if hmac.compare_digest(expected, candidate):
                matched_idx = idx
                break
        if matched_idx is not None:
            break

    if matched_idx is None:
        return {
            "valid": False,
            "reason": "signature_mismatch",
            "timestamp": parsed["timestamp"],
            "skew_seconds": skew,
            "matched_secret_index": None,
            "nonce": parsed["nonce"],
        }

    slot = "primary" if matched_idx == 0 else f"rotation_{matched_idx}"
    return {
        "valid": True,
        "reason": "ok",
        "timestamp": parsed["timestamp"],
        "skew_seconds": skew,
        "matched_secret_index": matched_idx,
        "matched_secret_slot": slot,
        "rotation_warning": matched_idx > 0,
        "nonce": parsed["nonce"],
    }


def check_replay_nonces(
    deliveries: list[dict[str, Any]],
    now: str | int,
    window_seconds: float = 300.0,
) -> dict[str, Any]:
    """Check delivery nonces against a sliding replay-guard window."""
    if not isinstance(deliveries, list):
        raise ValueError("deliveries must be a list")
    window = float(window_seconds)
    if window <= 0:
        raise ValueError("window_seconds must be positive")
    now_epoch = _to_epoch_seconds(now, "now")

    seen: dict[str, int] = {}
    accepted = 0
    replayed = 0
    expired = 0
    results: list[dict[str, Any]] = []

    for idx, item in enumerate(deliveries):
        if not isinstance(item, dict):
            raise ValueError(f"deliveries[{idx}] must be an object")
        nonce = str(item.get("nonce", "")).strip()
        if not nonce:
            raise ValueError(f"deliveries[{idx}].nonce must be non-empty")
        ts = _to_epoch_seconds(item.get("timestamp", ""), f"deliveries[{idx}].timestamp")
        age = now_epoch - ts

        if abs(age) > window:
            verdict = "rejected_expired"
            expired += 1
        elif nonce in seen:
            verdict = "rejected_replay"
            replayed += 1
        else:
            verdict = "accepted"
            accepted += 1
            seen[nonce] = ts

        results.append(
            {
                "index": idx,
                "nonce": nonce,
                "timestamp": ts,
                "age_seconds": age,
                "verdict": verdict,
            }
        )

    return {
        "window_seconds": window,
        "total_deliveries": len(deliveries),
        "accepted_count": accepted,
        "replay_blocked_count": replayed,
        "expired_blocked_count": expired,
        "results": results,
    }


TOOL_HANDLERS = {
    "sign_webhook_payload": sign_webhook_payload,
    "verify_webhook_signature": verify_webhook_signature,
    "check_replay_nonces": check_replay_nonces,
    "canonicalize_headers": canonicalize_headers,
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
    parser = argparse.ArgumentParser(description="Webhook Signature & Replay Guard Kit CLI")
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
