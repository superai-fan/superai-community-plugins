"""Offline JWT Header & Claims Policy Auditor - stdlib only.

Implements a compact pure-Python RFC 4648 base64url codec (no base64 module
decode calls, no secret keys, no network I/O) to decode and audit JWT headers
and payload claims against algorithm, TTL, issuer/audience, and PII policies.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any

PLUGIN_ID = "superai-jwt-claims-audit"

_B64U_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
_B64U_LOOKUP = {ch: idx for idx, ch in enumerate(_B64U_ALPHABET)}

DEFAULT_ALLOWED_ALGS = ("ES256", "ES384", "RS256", "RS384", "PS256", "EdDSA")
SYMMETRIC_ALGS = ("HS256", "HS384", "HS512")
_RISKY_HEADER_KEYS = ("jku", "x5u", "jwk", "x5c")
_SENSITIVE_CLAIM_TOKENS = ("password", "passwd", "secret", "ssn", "cvv", "credit_card", "private_key", "api_key")
_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "decode_jwt_offline",
        "description": "Decode JWT header and payload JSON segments offline using a pure-Python base64url codec (no signature verification).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string", "description": "Compact 3-part JWT string."},
            },
            "required": ["token"],
        },
    },
    {
        "name": "audit_jwt_policy",
        "description": "Audit a JWT token against algorithm allow-lists, risky header fields, expiry/nbf/iat, max TTL, iss/aud, and PII claim rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string", "description": "Compact 3-part JWT string."},
                "allowed_algs": {"type": "array", "items": {"type": "string"}, "description": "Allowed JWS alg values."},
                "expected_iss": {"type": "string", "description": "Optional expected issuer (iss) claim."},
                "expected_aud": {"type": "string", "description": "Optional expected audience (aud) claim."},
                "max_ttl_seconds": {"type": "integer", "description": "Maximum permitted exp-iat lifetime (default 86400)."},
                "clock_skew_seconds": {"type": "integer", "description": "Allowed clock skew in seconds (default 60)."},
                "now": {"type": "integer", "description": "Optional Unix epoch timestamp for deterministic checks."},
            },
            "required": ["token"],
        },
    },
    {
        "name": "compare_jwt_tokens",
        "description": "Compare header and claim differences between two JWT tokens offline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "token_a": {"type": "string", "description": "First JWT string (e.g. previous token)."},
                "token_b": {"type": "string", "description": "Second JWT string (e.g. refreshed token)."},
            },
            "required": ["token_a", "token_b"],
        },
    },
    {
        "name": "build_unsigned_test_jwt",
        "description": "Encode a synthetic unsigned JWT token strictly for offline policy unit tests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "object", "description": "JWT header object (e.g. {alg: ES256, typ: JWT})."},
                "claims": {"type": "object", "description": "JWT claims payload object."},
            },
            "required": ["header", "claims"],
        },
    },
]


def _pure_b64u_encode(data: bytes) -> str:
    out: list[str] = []
    n = len(data)
    i = 0
    while i < n:
        b0 = data[i]
        b1 = data[i + 1] if i + 1 < n else 0
        b2 = data[i + 2] if i + 2 < n else 0
        triple = (b0 << 16) | (b1 << 8) | b2
        out.append(_B64U_ALPHABET[(triple >> 18) & 0x3F])
        out.append(_B64U_ALPHABET[(triple >> 12) & 0x3F])
        if i + 1 < n:
            out.append(_B64U_ALPHABET[(triple >> 6) & 0x3F])
        if i + 2 < n:
            out.append(_B64U_ALPHABET[triple & 0x3F])
        i += 3
    return "".join(out)


def _pure_b64u_decode(text: str) -> bytes:
    clean = str(text or "").strip().rstrip("=")
    if not clean:
        return b""
    if len(clean) % 4 == 1:
        raise ValueError("Invalid base64url segment length")
    values: list[int] = []
    for ch in clean:
        val = _B64U_LOOKUP.get(ch)
        if val is None:
            raise ValueError(f"Invalid base64url character {ch!r}")
        values.append(val)

    out = bytearray()
    i = 0
    n = len(values)
    while i < n:
        rem = n - i
        v0 = values[i]
        v1 = values[i + 1] if i + 1 < n else 0
        v2 = values[i + 2] if i + 2 < n else 0
        v3 = values[i + 3] if i + 3 < n else 0
        triple = (v0 << 18) | (v1 << 12) | (v2 << 6) | v3
        out.append((triple >> 16) & 0xFF)
        if rem >= 3:
            out.append((triple >> 8) & 0xFF)
        if rem >= 4:
            out.append(triple & 0xFF)
        i += 4
    return bytes(out)


def build_unsigned_test_jwt(header: dict[str, Any], claims: dict[str, Any]) -> dict[str, Any]:
    """Build a synthetic unsigned JWT string for offline policy testing."""
    if not isinstance(header, dict) or not isinstance(claims, dict):
        raise ValueError("header and claims must be JSON objects")
    hdr_b = json.dumps(header, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    pay_b = json.dumps(claims, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    token = f"{_pure_b64u_encode(hdr_b)}.{_pure_b64u_encode(pay_b)}.unsigned-test-sig"
    return {
        "token": token,
        "signature_verified": False,
        "header": header,
        "claims": claims,
    }


def decode_jwt_offline(token: str) -> dict[str, Any]:
    """Decode JWT header and payload JSON offline without signature verification."""
    if not isinstance(token, str) or not token.strip():
        raise ValueError("token must be a non-empty string")
    raw = token.strip()
    parts = raw.split(".")
    if len(parts) != 3:
        raise ValueError(f"Expected 3-segment compact JWS token (got {len(parts)})")

    try:
        header = json.loads(_pure_b64u_decode(parts[0]).decode("utf-8"))
        claims = json.loads(_pure_b64u_decode(parts[1]).decode("utf-8"))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Failed to decode JWT segment: {exc}") from exc

    if not isinstance(header, dict) or not isinstance(claims, dict):
        raise ValueError("JWT header and payload must both decode to JSON objects")

    return {
        "signature_verified": False,
        "has_signature_segment": bool(parts[2]),
        "token_bytes": len(raw.encode("utf-8")),
        "header": header,
        "claims": claims,
    }


def _aud_matches(claim_aud: Any, expected: str) -> bool:
    if isinstance(claim_aud, str):
        return claim_aud == expected
    if isinstance(claim_aud, list):
        return expected in [str(x) for x in claim_aud]
    return False


def audit_jwt_policy(
    token: str,
    allowed_algs: list[str] | None = None,
    expected_iss: str | None = None,
    expected_aud: str | None = None,
    max_ttl_seconds: int = 86400,
    clock_skew_seconds: int = 60,
    now: int | None = None,
) -> dict[str, Any]:
    """Audit a decoded JWT header and payload against security policy rules."""
    decoded = decode_jwt_offline(token)
    header = decoded["header"]
    claims = decoded["claims"]
    findings: list[dict[str, str]] = []

    def _add(rule_id: str, severity: str, message: str) -> None:
        findings.append({"rule_id": rule_id, "severity": severity, "message": message})

    alg = str(header.get("alg") or "").strip()
    allow = set(allowed_algs if allowed_algs is not None else DEFAULT_ALLOWED_ALGS)
    if not alg:
        _add("JWT-HDR-001", "HIGH", "Header omits 'alg' field.")
    elif alg.lower() == "none":
        _add("JWT-HDR-002", "HIGH", "Insecure 'alg: none' bypasses cryptographic verification.")
    elif alg not in allow:
        sev = "MEDIUM" if alg in SYMMETRIC_ALGS else "HIGH"
        _add("JWT-HDR-003", sev, f"Algorithm '{alg}' is not in allowed policy list {sorted(allow)}.")

    if not decoded["has_signature_segment"] and alg.lower() != "none":
        _add("JWT-HDR-004", "HIGH", "Token omits signature segment.")

    for key in _RISKY_HEADER_KEYS:
        if key in header:
            _add("JWT-HDR-005", "HIGH", f"Header contains risky key-resolution parameter '{key}'.")

    typ = str(header.get("typ") or "").strip()
    if typ and typ.upper() not in ("JWT", "AT+JWT"):
        _add("JWT-HDR-006", "LOW", f"Unexpected header typ '{typ}'.")
    if "kid" not in header and alg.lower() != "none":
        _add("JWT-HDR-007", "LOW", "Header omits 'kid' key identifier; rotation diagnostics may be harder.")

    # Temporal claim checks
    current_ts = int(time.time()) if now is None else int(now)
    skew = max(0, min(600, int(clock_skew_seconds)))
    max_ttl = max(60, int(max_ttl_seconds))

    exp = claims.get("exp")
    iat = claims.get("iat")
    nbf = claims.get("nbf")

    if exp is None:
        _add("JWT-CLM-001", "HIGH", "Token omits 'exp' expiration claim.")
    elif not isinstance(exp, (int, float)) or isinstance(exp, bool):
        _add("JWT-CLM-002", "HIGH", "Claim 'exp' must be numeric Unix epoch seconds.")
    elif current_ts > int(exp) + skew:
        _add("JWT-CLM-003", "HIGH", f"Token expired ({current_ts - int(exp)}s past exp).")

    if nbf is not None:
        if not isinstance(nbf, (int, float)) or isinstance(nbf, bool):
            _add("JWT-CLM-004", "HIGH", "Claim 'nbf' must be numeric.")
        elif int(nbf) > current_ts + skew:
            _add("JWT-CLM-005", "HIGH", f"Token not valid yet ({int(nbf) - current_ts}s before nbf).")

    if iat is not None and isinstance(iat, (int, float)) and not isinstance(iat, bool):
        if int(iat) > current_ts + skew:
            _add("JWT-CLM-006", "MEDIUM", "Claim 'iat' is in the future beyond allowed clock skew.")
        if exp is not None and isinstance(exp, (int, float)) and not isinstance(exp, bool):
            ttl = int(exp) - int(iat)
            if ttl <= 0:
                _add("JWT-CLM-007", "HIGH", f"Invalid token lifetime exp - iat = {ttl}s.")
            elif ttl > max_ttl:
                _add("JWT-CLM-008", "MEDIUM", f"Token TTL ({ttl}s) exceeds policy limit ({max_ttl}s).")
    elif iat is None:
        _add("JWT-CLM-009", "LOW", "Token omits 'iat' issued-at claim.")

    # Identity & audience bindings
    if expected_iss and claims.get("iss") != expected_iss:
        _add("JWT-CLM-010", "HIGH", f"Issuer mismatch: expected '{expected_iss}', got '{claims.get('iss')}'.")
    if expected_aud and not _aud_matches(claims.get("aud"), expected_aud):
        _add("JWT-CLM-011", "HIGH", f"Audience mismatch: expected '{expected_aud}', got {claims.get('aud')!r}.")
    if "sub" not in claims:
        _add("JWT-CLM-012", "LOW", "Token omits 'sub' subject claim.")
    if "jti" not in claims:
        _add("JWT-CLM-013", "LOW", "Token omits 'jti' unique identifier claim.")

    # Sensitive field check
    for ck, cv in claims.items():
        if any(tok in str(ck).lower() for tok in _SENSITIVE_CLAIM_TOKENS) and cv not in (None, ""):
            _add("JWT-SEC-001", "HIGH", f"Sensitive-looking claim '{ck}' exposed in plaintext JWT payload.")

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_sev = 0
    for f in findings:
        counts[f["severity"]] += 1
        max_sev = max(max_sev, _SEVERITY_RANK[f["severity"]])

    return {
        "passed": max_sev < _SEVERITY_RANK["HIGH"],
        "signature_verified": False,
        "alg": alg,
        "counts": counts,
        "header": header,
        "claims": claims,
        "findings": findings,
    }


def compare_jwt_tokens(token_a: str, token_b: str) -> dict[str, Any]:
    """Compare header and claim differences between two JWT tokens."""
    da = decode_jwt_offline(token_a)
    db = decode_jwt_offline(token_b)

    def _diff_dict(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
        added = {k: right[k] for k in sorted(set(right) - set(left))}
        removed = {k: left[k] for k in sorted(set(left) - set(right))}
        changed = {
            k: {"before": left[k], "after": right[k]}
            for k in sorted(set(left) & set(right))
            if left[k] != right[k]
        }
        return {"added": added, "removed": removed, "changed": changed}

    hdr_diff = _diff_dict(da["header"], db["header"])
    clm_diff = _diff_dict(da["claims"], db["claims"])
    return {
        "signature_verified": False,
        "header_diff": hdr_diff,
        "claims_diff": clm_diff,
        "identical_claims": not any(clm_diff.values()),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "decode_jwt_offline":
        return decode_jwt_offline(token=args["token"])
    if name == "audit_jwt_policy":
        return audit_jwt_policy(
            token=args["token"],
            allowed_algs=args.get("allowed_algs"),
            expected_iss=args.get("expected_iss"),
            expected_aud=args.get("expected_aud"),
            max_ttl_seconds=args.get("max_ttl_seconds", 86400),
            clock_skew_seconds=args.get("clock_skew_seconds", 60),
            now=args.get("now"),
        )
    if name == "compare_jwt_tokens":
        return compare_jwt_tokens(token_a=args["token_a"], token_b=args["token_b"])
    if name == "build_unsigned_test_jwt":
        return build_unsigned_test_jwt(header=args["header"], claims=args["claims"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline JWT Header & Claims Policy Auditor CLI")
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
