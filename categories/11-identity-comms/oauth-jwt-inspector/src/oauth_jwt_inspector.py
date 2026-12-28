"""OAuth JWT Inspector — offline base64url JWT decoder, claims auditor, HS256 verifier & linter."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import hmac
import json
import sys
import time
from typing import Any

PLUGIN_ID = "superai-oauth-jwt-inspector"

_REMOTE_HEADER_KEYS = frozenset({"jku", "x5u", "jwk", "x5c"})
_SENSITIVE_CLAIM_KEYS = frozenset({
    "password",
    "passwd",
    "secret",
    "api_key",
    "apikey",
    "private_key",
    "ssn",
    "credit_card",
    "card_number",
    "access_token",
    "refresh_token",
})
_TIME_CLAIMS = ("exp", "nbf", "iat", "auth_time")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "decode_jwt",
        "description": "Decode a compact JWT header and payload offline using base64url.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string"},
            },
            "required": ["token"],
        },
    },
    {
        "name": "audit_jwt_claims",
        "description": "Audit JWT exp, nbf, iat, aud, and iss claims against a reference timestamp and expectations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string"},
                "now": {"type": "integer"},
                "leeway_seconds": {"type": "integer", "minimum": 0, "default": 60},
                "expected_issuer": {"type": "string"},
                "expected_audience": {"type": "string"},
                "max_lifetime_seconds": {"type": "integer", "minimum": 60, "default": 86400},
            },
            "required": ["token"],
        },
    },
    {
        "name": "verify_hs256_jwt",
        "description": "Verify an HS256 JWT signature offline using stdlib hmac.compare_digest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string"},
                "secret": {"type": "string"},
                "audit_claims": {"type": "boolean", "default": True},
                "now": {"type": "integer"},
                "leeway_seconds": {"type": "integer", "minimum": 0, "default": 60},
                "expected_issuer": {"type": "string"},
                "expected_audience": {"type": "string"},
            },
            "required": ["token", "secret"],
        },
    },
    {
        "name": "lint_jwt_security",
        "description": "Run an offline security checklist over JWT headers, claims, lifetime, and optional secret length.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string"},
                "now": {"type": "integer"},
                "secret_length": {"type": "integer", "minimum": 0},
                "max_lifetime_seconds": {"type": "integer", "minimum": 60, "default": 86400},
            },
            "required": ["token"],
        },
    },
]


def _b64url_decode(segment: str) -> bytes:
    if not segment:
        raise ValueError("Empty base64url segment")
    if not all(ch.isalnum() or ch in "-_" for ch in segment):
        raise ValueError("Invalid character in base64url segment")
    padded = segment + ("=" * ((4 - len(segment) % 4) % 4))
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except ValueError as exc:
        raise ValueError(f"Invalid base64url encoding: {exc}") from exc


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _format_utc(ts: int | float) -> str:
    return dt.datetime.fromtimestamp(float(ts), tz=dt.timezone.utc).isoformat().replace("+00:00", "Z")


def _split_and_parse(token: str) -> tuple[str, str, str, dict[str, Any], dict[str, Any]]:
    cleaned = token.strip()
    if cleaned.lower().startswith("bearer "):
        cleaned = cleaned[7:].strip()
    parts = cleaned.split(".")
    if len(parts) != 3:
        raise ValueError(f"JWT must have exactly 3 dot-separated segments (got {len(parts)})")
    hdr_b64, pay_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(hdr_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(pay_b64).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"JWT segment is not valid UTF-8 JSON: {exc}") from exc
    if not isinstance(header, dict) or not isinstance(payload, dict):
        raise ValueError("JWT header and payload must be JSON objects")
    return hdr_b64, pay_b64, sig_b64, header, payload


def decode_jwt(token: str) -> dict[str, Any]:
    """Decode JWT header and payload without signature verification."""
    _, _, sig_b64, header, payload = _split_and_parse(token)
    timestamps: dict[str, str] = {}
    for key in _TIME_CLAIMS:
        val = payload.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            timestamps[key] = _format_utc(val)
    return {
        "header": header,
        "payload": payload,
        "algorithm": header.get("alg"),
        "type": header.get("typ"),
        "key_id": header.get("kid"),
        "has_signature": bool(sig_b64),
        "signature_length": len(sig_b64),
        "timestamps_utc": timestamps,
    }


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def audit_jwt_claims(
    token: str,
    *,
    now: int | None = None,
    leeway_seconds: int = 60,
    expected_issuer: str | None = None,
    expected_audience: str | None = None,
    max_lifetime_seconds: int = 86400,
) -> dict[str, Any]:
    """Audit standard JWT time and identity claims."""
    _, _, _, header, payload = _split_and_parse(token)
    ref_now = int(time.time()) if now is None else int(now)
    leeway = max(0, int(leeway_seconds))
    issues: list[dict[str, str]] = []

    exp = payload.get("exp")
    if exp is None:
        issues.append({"claim": "exp", "severity": "high", "message": "Missing expiration (exp) claim"})
    elif not _is_number(exp):
        issues.append({"claim": "exp", "severity": "high", "message": "exp claim must be numeric"})
    elif float(exp) + leeway <= ref_now:
        issues.append({"claim": "exp", "severity": "high", "message": f"Token expired at {_format_utc(exp)}"})

    nbf = payload.get("nbf")
    if nbf is not None:
        if not _is_number(nbf):
            issues.append({"claim": "nbf", "severity": "medium", "message": "nbf claim must be numeric"})
        elif float(nbf) - leeway > ref_now:
            issues.append({"claim": "nbf", "severity": "high", "message": f"Token not valid before {_format_utc(nbf)}"})

    iat = payload.get("iat")
    if iat is None:
        issues.append({"claim": "iat", "severity": "low", "message": "Missing issued-at (iat) claim"})
    elif not _is_number(iat):
        issues.append({"claim": "iat", "severity": "medium", "message": "iat claim must be numeric"})
    elif float(iat) - leeway > ref_now:
        issues.append({"claim": "iat", "severity": "medium", "message": f"Token issued in the future ({_format_utc(iat)})"})

    lifetime_seconds: int | None = None
    if _is_number(exp) and _is_number(iat):
        lifetime_seconds = int(float(exp) - float(iat))
        if lifetime_seconds <= 0:
            issues.append({"claim": "exp", "severity": "high", "message": "exp must be greater than iat"})
        elif lifetime_seconds > max_lifetime_seconds:
            issues.append({
                "claim": "exp",
                "severity": "medium",
                "message": f"Token lifetime ({lifetime_seconds}s) exceeds policy max ({max_lifetime_seconds}s)",
            })

    iss = payload.get("iss")
    if expected_issuer is not None:
        if iss != expected_issuer:
            issues.append({
                "claim": "iss",
                "severity": "high",
                "message": f"Issuer mismatch: expected {expected_issuer!r}, got {iss!r}",
            })
    elif not iss:
        issues.append({"claim": "iss", "severity": "low", "message": "Missing issuer (iss) claim"})

    aud = payload.get("aud")
    if expected_audience is not None:
        aud_list = [aud] if isinstance(aud, str) else (aud if isinstance(aud, list) else [])
        if expected_audience not in aud_list:
            issues.append({
                "claim": "aud",
                "severity": "high",
                "message": f"Audience mismatch: expected {expected_audience!r}",
            })
    elif not aud:
        issues.append({"claim": "aud", "severity": "low", "message": "Missing audience (aud) claim"})

    if not payload.get("sub"):
        issues.append({"claim": "sub", "severity": "info", "message": "Missing subject (sub) claim"})

    high_count = sum(1 for item in issues if item["severity"] == "high")
    return {
        "valid": high_count == 0,
        "algorithm": header.get("alg"),
        "reference_time_utc": _format_utc(ref_now),
        "lifetime_seconds": lifetime_seconds,
        "issue_count": len(issues),
        "issues": issues,
    }


def verify_hs256_jwt(
    token: str,
    secret: str,
    *,
    audit_claims: bool = True,
    now: int | None = None,
    leeway_seconds: int = 60,
    expected_issuer: str | None = None,
    expected_audience: str | None = None,
) -> dict[str, Any]:
    """Verify an HS256 JWT signature using constant-time HMAC comparison."""
    if not isinstance(secret, str) or not secret:
        raise ValueError("secret must be a non-empty string")
    hdr_b64, pay_b64, sig_b64, header, payload = _split_and_parse(token)
    alg = header.get("alg")
    if alg != "HS256":
        return {
            "signature_valid": False,
            "verified": False,
            "algorithm": alg,
            "reason": f"Rejected algorithm {alg!r}; only HS256 is supported by this verifier",
            "claims_audit": None,
        }
    if not sig_b64:
        return {
            "signature_valid": False,
            "verified": False,
            "algorithm": alg,
            "reason": "Missing JWT signature segment",
            "claims_audit": None,
        }

    signing_input = f"{hdr_b64}.{pay_b64}".encode("ascii")
    expected_sig = _b64url_encode(
        hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    )
    sig_ok = hmac.compare_digest(sig_b64, expected_sig)
    audit_res = (
        audit_jwt_claims(
            token,
            now=now,
            leeway_seconds=leeway_seconds,
            expected_issuer=expected_issuer,
            expected_audience=expected_audience,
        )
        if audit_claims
        else None
    )
    claims_ok = True if audit_res is None else bool(audit_res["valid"])
    return {
        "signature_valid": sig_ok,
        "verified": sig_ok and claims_ok,
        "algorithm": alg,
        "reason": "ok" if (sig_ok and claims_ok) else ("signature mismatch" if not sig_ok else "claims check failed"),
        "subject": payload.get("sub"),
        "claims_audit": audit_res,
    }


def lint_jwt_security(
    token: str,
    *,
    now: int | None = None,
    secret_length: int | None = None,
    max_lifetime_seconds: int = 86400,
) -> dict[str, Any]:
    """Evaluate an offline JWT security checklist and compute a 0-100 hygiene score."""
    _, _, sig_b64, header, payload = _split_and_parse(token)
    findings: list[dict[str, str]] = []
    score = 100

    alg = str(header.get("alg") or "")
    if not alg or alg.lower() == "none":
        findings.append({"rule": "alg_none", "severity": "critical", "message": "Unsigned alg='none' or missing alg"})
        score -= 50
    elif alg not in ("HS256", "HS384", "HS512", "RS256", "RS384", "RS512", "ES256", "ES384", "ES512", "PS256", "EdDSA"):
        findings.append({"rule": "alg_unknown", "severity": "medium", "message": f"Uncommon JWT alg: {alg!r}"})
        score -= 10

    if not sig_b64:
        findings.append({"rule": "empty_signature", "severity": "critical", "message": "JWT has an empty signature"})
        score -= 40

    for risky in sorted(_REMOTE_HEADER_KEYS.intersection(header.keys())):
        findings.append({
            "rule": "remote_header_key",
            "severity": "high",
            "message": f"Header contains embedded/remote key parameter {risky!r}",
        })
        score -= 20

    if "crit" in header:
        findings.append({"rule": "crit_header", "severity": "medium", "message": "Header uses 'crit'; ensure strict verifier enforcement"})
        score -= 5

    if secret_length is not None and alg.startswith("HS") and secret_length < 32:
        findings.append({
            "rule": "weak_hmac_secret",
            "severity": "high",
            "message": f"HMAC secret length ({secret_length}) is below recommended 32 bytes",
        })
        score -= 20

    claim_audit = audit_jwt_claims(token, now=now, max_lifetime_seconds=max_lifetime_seconds)
    for item in claim_audit["issues"]:
        sev = item["severity"]
        penalty = {"high": 15, "medium": 8, "low": 4, "info": 0}.get(sev, 0)
        findings.append({"rule": f"claim_{item['claim']}", "severity": sev, "message": item["message"]})
        score -= penalty

    lower_keys = {k.lower() for k in payload.keys()}
    for sens in sorted(_SENSITIVE_CLAIM_KEYS.intersection(lower_keys)):
        findings.append({
            "rule": "sensitive_payload_key",
            "severity": "high",
            "message": f"Payload exposes potentially sensitive key {sens!r} in clear base64url",
        })
        score -= 15

    if not payload.get("jti"):
        findings.append({"rule": "missing_jti", "severity": "info", "message": "Consider adding jti for replay tracking"})

    clamped = max(0, min(100, score))
    return {
        "score": clamped,
        "grade": "A" if clamped >= 90 else ("B" if clamped >= 75 else ("C" if clamped >= 60 else "F")),
        "finding_count": len(findings),
        "findings": findings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "decode_jwt":
            return {"ok": True, "result": decode_jwt(str(args["token"]))}
        if tool_name == "audit_jwt_claims":
            return {
                "ok": True,
                "result": audit_jwt_claims(
                    str(args["token"]),
                    now=args.get("now"),
                    leeway_seconds=int(args.get("leeway_seconds", 60)),
                    expected_issuer=args.get("expected_issuer"),
                    expected_audience=args.get("expected_audience"),
                    max_lifetime_seconds=int(args.get("max_lifetime_seconds", 86400)),
                ),
            }
        if tool_name == "verify_hs256_jwt":
            return {
                "ok": True,
                "result": verify_hs256_jwt(
                    str(args["token"]),
                    str(args["secret"]),
                    audit_claims=bool(args.get("audit_claims", True)),
                    now=args.get("now"),
                    leeway_seconds=int(args.get("leeway_seconds", 60)),
                    expected_issuer=args.get("expected_issuer"),
                    expected_audience=args.get("expected_audience"),
                ),
            }
        if tool_name == "lint_jwt_security":
            return {
                "ok": True,
                "result": lint_jwt_security(
                    str(args["token"]),
                    now=args.get("now"),
                    secret_length=args.get("secret_length"),
                    max_lifetime_seconds=int(args.get("max_lifetime_seconds", 86400)),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OAuth JWT Inspector CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON --args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(parsed.tool, args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
