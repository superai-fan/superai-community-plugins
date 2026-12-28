"""Pure-stdlib offline JWT/JWS (HS256/384/512) and JWKS inspector and verifier."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import sys
import time
from typing import Any

PLUGIN_ID = "superai-jwt-jwks-verifier"

_HMAC_ALGS: dict[str, Any] = {
    "HS256": hashlib.sha256,
    "HS384": hashlib.sha384,
    "HS512": hashlib.sha512,
}
_MIN_HMAC_BYTES: dict[str, int] = {
    "HS256": 32,
    "HS384": 48,
    "HS512": 64,
}
_WEAK_RSA_BYTES = 256  # 2048 bits
_PRIVATE_JWK_FIELDS = frozenset({"d", "p", "q", "dp", "dq", "qi", "oth"})
_SAFE_RSA_EC_ALGS = frozenset({"RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512", "EdDSA"})
_ALLOWED_EC_CURVES = frozenset({"P-256", "P-384", "P-521"})
_ALLOWED_OKP_CURVES = frozenset({"Ed25519", "Ed448", "X25519", "X448"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "decode_jwt",
        "description": "Decode a JWT/JWS token offline and inspect header/payload security flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string", "description": "Compact JWT/JWS string."},
            },
            "required": ["token"],
        },
    },
    {
        "name": "verify_jwt_hs",
        "description": "Verify an HS256/HS384/HS512 JWT signature (constant-time) and optional claims.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string"},
                "secret": {"type": "string"},
                "allowed_algs": {"type": "array", "items": {"type": "string"}},
                "now": {"type": "integer"},
                "leeway": {"type": "integer"},
                "issuer": {"type": "string"},
                "audience": {"type": "string"},
                "max_ttl_seconds": {"type": "integer"},
            },
            "required": ["token", "secret"],
        },
    },
    {
        "name": "validate_claims",
        "description": "Validate JWT claims (exp, nbf, iat, iss, aud, required fields, max TTL).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "claims": {"type": "object"},
                "now": {"type": "integer"},
                "leeway": {"type": "integer"},
                "issuer": {"type": "string"},
                "audience": {"type": "string"},
                "required_claims": {"type": "array", "items": {"type": "string"}},
                "max_ttl_seconds": {"type": "integer"},
            },
            "required": ["claims"],
        },
    },
    {
        "name": "audit_jwks",
        "description": "Audit a JWKS key set for rotation readiness, weak parameters, and private fields.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jwks": {"type": "object"},
            },
            "required": ["jwks"],
        },
    },
    {
        "name": "sign_jwt_hs",
        "description": "Sign a payload into a compact HS256/HS384/HS512 JWT offline for testing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "secret": {"type": "string"},
                "alg": {"type": "string", "enum": ["HS256", "HS384", "HS512"]},
                "header": {"type": "object"},
            },
            "required": ["payload", "secret"],
        },
    },
]


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    if not isinstance(segment, str):
        raise ValueError("JWT segment must be a string")
    if any(ch.isspace() for ch in segment):
        raise ValueError("JWT segment contains whitespace")
    pad_len = (-len(segment)) % 4
    if pad_len == 3:
        raise ValueError("Invalid Base64URL length")
    padded = segment + ("=" * pad_len)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise ValueError(f"Invalid Base64URL encoding: {exc}") from exc


def _json_dumps_compact(obj: dict[str, Any]) -> bytes:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode("utf-8")


def _split_jwt(token: str) -> tuple[str, str, str]:
    if not isinstance(token, str) or not token.strip():
        raise ValueError("token must be a non-empty string")
    raw = token.strip()
    if raw.lower().startswith("bearer "):
        raw = raw[7:].strip()
    parts = raw.split(".")
    if len(parts) == 5:
        raise ValueError("JWE (5-part encrypted token) is not supported; expected 3-part JWS")
    if len(parts) != 3:
        raise ValueError(f"Invalid JWT format: expected 3 segments, got {len(parts)}")
    return parts[0], parts[1], parts[2]


def _decode_json_object(segment: str, label: str) -> dict[str, Any]:
    raw = _b64url_decode(segment)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid {label} JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"JWT {label} must be a JSON object")
    return data


def _add_finding(
    findings: list[dict[str, str]],
    rule_id: str,
    severity: str,
    message: str,
    remediation: str,
) -> None:
    findings.append({
        "id": rule_id,
        "severity": severity,
        "message": message,
        "remediation": remediation,
    })


def decode_jwt(token: str) -> dict[str, Any]:
    """Decode a JWT/JWS token offline and inspect header/payload hygiene."""
    h_seg, p_seg, s_seg = _split_jwt(token)
    header = _decode_json_object(h_seg, "header")
    payload = _decode_json_object(p_seg, "payload")
    findings: list[dict[str, str]] = []

    alg = str(header.get("alg", ""))
    alg_low = alg.lower()
    if not alg:
        _add_finding(findings, "JWT-MISSING-ALG", "critical", "Missing 'alg' header field.", "Specify an explicit strong algorithm.")
    elif alg_low == "none":
        _add_finding(findings, "JWT-ALG-NONE", "critical", "Token uses insecure alg='none' (signature bypass risk).", "Reject alg='none' and enforce an explicit allow-list.")
    elif alg not in _HMAC_ALGS and alg not in _SAFE_RSA_EC_ALGS:
        _add_finding(findings, "JWT-UNKNOWN-ALG", "high", f"Unrecognized or legacy algorithm '{alg}'.", "Use HS256/384/512, RS256+, PS256+, ES256+, or EdDSA.")

    if not s_seg:
        _add_finding(findings, "JWT-EMPTY-SIG", "critical", "Signature segment is empty.", "Require non-empty cryptographic signatures.")
    if "jwk" in header or "jku" in header or "x5u" in header:
        _add_finding(
            findings, "JWT-EMBEDDED-KEY-REF", "high",
            "Header contains untrusted embedded key or remote URL reference (jwk/jku/x5u).",
            "Ignore untrusted header URLs and resolve keys from a pinned local JWKS.",
        )
    if "kid" not in header:
        _add_finding(findings, "JWT-MISSING-KID", "low", "Header is missing 'kid' key identifier.", "Include 'kid' to support zero-downtime key rotation.")
    if "exp" not in payload:
        _add_finding(findings, "JWT-MISSING-EXP", "medium", "Payload is missing 'exp' expiration claim.", "Always set a bounded 'exp' timestamp on issued tokens.")
    if "iss" not in payload:
        _add_finding(findings, "JWT-MISSING-ISS", "low", "Payload is missing 'iss' issuer claim.", "Set and verify 'iss' across services.")
    if "aud" not in payload:
        _add_finding(findings, "JWT-MISSING-AUD", "low", "Payload is missing 'aud' audience claim.", "Bind tokens to explicit intended audiences.")

    return {
        "header": header,
        "payload": payload,
        "signature_present": bool(s_seg),
        "signature_length_bytes": len(_b64url_decode(s_seg)) if s_seg else 0,
        "alg": alg,
        "findings": findings,
        "risk_level": (
            "critical" if any(f["severity"] == "critical" for f in findings)
            else "high" if any(f["severity"] == "high" for f in findings)
            else "medium" if any(f["severity"] == "medium" for f in findings)
            else "low"
        ),
    }


def sign_jwt_hs(
    payload: dict[str, Any],
    secret: str,
    alg: str = "HS256",
    header: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a compact HS256/HS384/HS512 JWT offline for local testing."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    if not isinstance(secret, str) or not secret:
        raise ValueError("secret must be a non-empty string")
    norm_alg = alg.strip().upper()
    if norm_alg not in _HMAC_ALGS:
        raise ValueError(f"Unsupported HMAC algorithm: {alg}. Expected HS256, HS384, or HS512")

    hdr = dict(header) if isinstance(header, dict) else {}
    hdr["alg"] = norm_alg
    hdr.setdefault("typ", "JWT")

    h_seg = _b64url_encode(_json_dumps_compact(hdr))
    p_seg = _b64url_encode(_json_dumps_compact(payload))
    signing_input = f"{h_seg}.{p_seg}".encode("ascii")
    digest = hmac.new(secret.encode("utf-8"), signing_input, _HMAC_ALGS[norm_alg]).digest()
    s_seg = _b64url_encode(digest)

    warnings: list[str] = []
    min_len = _MIN_HMAC_BYTES[norm_alg]
    if len(secret.encode("utf-8")) < min_len:
        warnings.append(f"Secret length ({len(secret.encode('utf-8'))} bytes) is below recommended {min_len} bytes for {norm_alg}.")
    return {
        "token": f"{h_seg}.{p_seg}.{s_seg}",
        "alg": norm_alg,
        "header": hdr,
        "warnings": warnings,
    }


def validate_claims(
    claims: dict[str, Any],
    now: int | None = None,
    leeway: int = 30,
    issuer: str | None = None,
    audience: str | None = None,
    required_claims: list[str] | None = None,
    max_ttl_seconds: int | None = None,
) -> dict[str, Any]:
    """Validate standard JWT time, issuer, audience, and lifetime claims."""
    if not isinstance(claims, dict):
        raise ValueError("claims must be a JSON object")
    if not isinstance(leeway, int) or leeway < 0:
        raise ValueError("leeway must be a non-negative integer")
    current = int(time.time()) if now is None else int(now)
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    for req in required_claims or []:
        if req not in claims or claims[req] in (None, ""):
            errors.append({"code": "CLAIM-MISSING", "claim": str(req), "message": f"Required claim '{req}' is missing."})

    exp = claims.get("exp")
    if exp is not None:
        if not isinstance(exp, (int, float)) or isinstance(exp, bool):
            errors.append({"code": "CLAIM-EXP-TYPE", "claim": "exp", "message": "'exp' must be a numeric timestamp."})
        elif current > exp + leeway:
            errors.append({"code": "CLAIM-EXPIRED", "claim": "exp", "message": f"Token expired at {exp} (now={current}, leeway={leeway})."})

    nbf = claims.get("nbf")
    if nbf is not None:
        if not isinstance(nbf, (int, float)) or isinstance(nbf, bool):
            errors.append({"code": "CLAIM-NBF-TYPE", "claim": "nbf", "message": "'nbf' must be a numeric timestamp."})
        elif current + leeway < nbf:
            errors.append({"code": "CLAIM-NOT-YET-VALID", "claim": "nbf", "message": f"Token not valid before {nbf} (now={current}, leeway={leeway})."})

    iat = claims.get("iat")
    if iat is not None:
        if not isinstance(iat, (int, float)) or isinstance(iat, bool):
            errors.append({"code": "CLAIM-IAT-TYPE", "claim": "iat", "message": "'iat' must be a numeric timestamp."})
        elif iat > current + leeway:
            errors.append({"code": "CLAIM-IAT-FUTURE", "claim": "iat", "message": f"Token 'iat' ({iat}) is in the future (now={current})."})

    ttl: int | None = None
    if isinstance(exp, (int, float)) and not isinstance(exp, bool) and isinstance(iat, (int, float)) and not isinstance(iat, bool):
        ttl = int(exp - iat)
        if ttl <= 0:
            errors.append({"code": "CLAIM-INVALID-TTL", "claim": "exp", "message": "Token 'exp' must be greater than 'iat'."})
        elif max_ttl_seconds is not None and ttl > max_ttl_seconds:
            errors.append({"code": "CLAIM-TTL-TOO-LONG", "claim": "exp", "message": f"Token TTL ({ttl}s) exceeds max allowed ({max_ttl_seconds}s)."})
        elif ttl > 86400:
            warnings.append({"code": "CLAIM-LONG-TTL", "claim": "exp", "message": f"Token TTL ({ttl}s) exceeds 24 hours."})

    if issuer is not None:
        if claims.get("iss") != issuer:
            errors.append({"code": "CLAIM-ISS-MISMATCH", "claim": "iss", "message": f"Expected issuer '{issuer}', got '{claims.get('iss')}'."})

    if audience is not None:
        aud = claims.get("aud")
        matched = (aud == audience) if isinstance(aud, str) else (isinstance(aud, list) and audience in aud)
        if not matched:
            errors.append({"code": "CLAIM-AUD-MISMATCH", "claim": "aud", "message": f"Token audience does not match '{audience}'."})

    return {
        "valid": len(errors) == 0,
        "checked_at": current,
        "ttl_seconds": ttl,
        "errors": errors,
        "warnings": warnings,
    }


def verify_jwt_hs(
    token: str,
    secret: str,
    allowed_algs: list[str] | None = None,
    now: int | None = None,
    leeway: int = 30,
    issuer: str | None = None,
    audience: str | None = None,
    max_ttl_seconds: int | None = None,
) -> dict[str, Any]:
    """Verify HS256/HS384/HS512 JWT signature using constant-time comparison."""
    if not isinstance(secret, str) or not secret:
        raise ValueError("secret must be a non-empty string")
    h_seg, p_seg, s_seg = _split_jwt(token)
    header = _decode_json_object(h_seg, "header")
    payload = _decode_json_object(p_seg, "payload")

    alg = str(header.get("alg", ""))
    allow = [a.strip().upper() for a in (allowed_algs or list(_HMAC_ALGS.keys()))]
    errors: list[str] = []
    warnings: list[str] = []

    if alg.lower() == "none":
        errors.append("Rejected alg='none' downgrade attempt.")
    elif alg not in _HMAC_ALGS:
        errors.append(f"Unsupported or disallowed signing algorithm: '{alg}'.")
    elif alg not in allow:
        errors.append(f"Algorithm '{alg}' is not in allowed_algs {allow}.")

    signature_valid = False
    if not errors and s_seg:
        actual_sig = _b64url_decode(s_seg)
        signing_input = f"{h_seg}.{p_seg}".encode("ascii")
        expected_sig = hmac.new(secret.encode("utf-8"), signing_input, _HMAC_ALGS[alg]).digest()
        signature_valid = hmac.compare_digest(actual_sig, expected_sig)
        if not signature_valid:
            errors.append("HMAC signature mismatch.")
        min_len = _MIN_HMAC_BYTES[alg]
        if len(secret.encode("utf-8")) < min_len:
            warnings.append(f"HMAC secret shorter than recommended {min_len} bytes for {alg}.")
    elif not s_seg:
        errors.append("Missing signature segment.")

    claims_check = validate_claims(
        payload,
        now=now,
        leeway=leeway,
        issuer=issuer,
        audience=audience,
        max_ttl_seconds=max_ttl_seconds,
    )
    if not claims_check["valid"]:
        errors.extend(e["message"] for e in claims_check["errors"])

    return {
        "valid": signature_valid and claims_check["valid"] and not errors,
        "signature_valid": signature_valid,
        "alg": alg,
        "header": header,
        "payload": payload,
        "claims_validation": claims_check,
        "errors": errors,
        "warnings": warnings,
    }


def audit_jwks(jwks: dict[str, Any]) -> dict[str, Any]:
    """Audit a JWKS document for key strength, rotation hygiene, and leaks."""
    if not isinstance(jwks, dict) or not isinstance(jwks.get("keys"), list):
        raise ValueError("jwks must be an object containing a 'keys' list")
    keys = jwks["keys"]
    findings: list[dict[str, Any]] = []
    seen_kids: dict[str, int] = {}
    sig_keys = 0
    kty_counts: dict[str, int] = {}

    if not keys:
        _add_finding(findings, "JWKS-EMPTY", "high", "JWKS contains zero keys.", "Publish at least one active signing key.")

    for idx, key in enumerate(keys):
        if not isinstance(key, dict):
            _add_finding(findings, "JWKS-INVALID-ENTRY", "high", f"Key entry at index {idx} is not an object.", "Ensure every entry is a valid JWK object.")
            continue
        kty = str(key.get("kty", "")).upper()
        kid = str(key.get("kid", "")).strip()
        use = str(key.get("use", "")).lower()
        alg = str(key.get("alg", ""))
        kty_counts[kty or "UNKNOWN"] = kty_counts.get(kty or "UNKNOWN", 0) + 1
        if not use or use == "sig":
            sig_keys += 1

        if not kid:
            findings.append({"id": "JWKS-MISSING-KID", "severity": "medium", "key_index": idx, "message": f"Key[{idx}] lacks 'kid' identifier.", "remediation": "Assign unique 'kid' values to all keys."})
        else:
            seen_kids[kid] = seen_kids.get(kid, 0) + 1
            if seen_kids[kid] > 1:
                findings.append({"id": "JWKS-DUPLICATE-KID", "severity": "high", "key_index": idx, "message": f"Duplicate kid '{kid}' detected.", "remediation": "Ensure every key in JWKS has a unique 'kid'."})

        if not use:
            findings.append({"id": "JWKS-MISSING-USE", "severity": "low", "key_index": idx, "message": f"Key[{idx}] ({kid or 'no-kid'}) missing 'use' ('sig'/'enc').", "remediation": "Explicitly declare 'use': 'sig' or 'enc'."})
        if not alg:
            findings.append({"id": "JWKS-MISSING-ALG", "severity": "low", "key_index": idx, "message": f"Key[{idx}] ({kid or 'no-kid'}) missing 'alg'.", "remediation": "Pin the intended signing/encryption algorithm per key."})
        elif alg.lower() == "none":
            findings.append({"id": "JWKS-ALG-NONE", "severity": "critical", "key_index": idx, "message": f"Key[{idx}] declares insecure alg='none'.", "remediation": "Remove alg='none' keys immediately."})

        leaked_priv = sorted(set(key.keys()) & _PRIVATE_JWK_FIELDS)
        if leaked_priv:
            findings.append({"id": "JWKS-PRIVATE-MATERIAL", "severity": "critical", "key_index": idx, "message": f"Key[{idx}] exposes private JWK field(s): {', '.join(leaked_priv)}.", "remediation": "Never publish private key fields in a public JWKS."})

        if kty == "RSA":
            n_val = key.get("n")
            if isinstance(n_val, str) and n_val:
                try:
                    mod_len = len(_b64url_decode(n_val))
                    if mod_len < _WEAK_RSA_BYTES:
                        findings.append({"id": "JWKS-WEAK-RSA", "severity": "high", "key_index": idx, "message": f"RSA key[{idx}] modulus is only {mod_len * 8} bits (< 2048).", "remediation": "Rotate to RSA >= 2048 bits (or EC P-256 / Ed25519)."})
                except ValueError:
                    findings.append({"id": "JWKS-INVALID-RSA-MOD", "severity": "high", "key_index": idx, "message": f"RSA key[{idx}] has invalid Base64URL modulus 'n'.", "remediation": "Regenerate the JWK from a valid public key."})
            else:
                findings.append({"id": "JWKS-MISSING-RSA-MOD", "severity": "high", "key_index": idx, "message": f"RSA key[{idx}] is missing modulus 'n'.", "remediation": "Include valid 'n' and 'e' parameters."})
        elif kty == "EC":
            crv = str(key.get("crv", ""))
            if crv not in _ALLOWED_EC_CURVES:
                findings.append({"id": "JWKS-UNSUPPORTED-CURVE", "severity": "high", "key_index": idx, "message": f"EC key[{idx}] uses unsupported or weak curve '{crv}'.", "remediation": "Use P-256, P-384, or P-521."})
        elif kty == "OKP":
            crv = str(key.get("crv", ""))
            if crv not in _ALLOWED_OKP_CURVES:
                findings.append({"id": "JWKS-UNSUPPORTED-OKP", "severity": "high", "key_index": idx, "message": f"OKP key[{idx}] uses unsupported curve '{crv}'.", "remediation": "Use Ed25519, Ed448, X25519, or X448."})
        elif kty == "OCT":
            findings.append({"id": "JWKS-SYMMETRIC-PUBLIC", "severity": "critical", "key_index": idx, "message": f"Symmetric 'oct' key[{idx}] should not appear in a public JWKS.", "remediation": "Use asymmetric keys (RSA/EC/OKP) for published JWKS."})
        else:
            findings.append({"id": "JWKS-UNKNOWN-KTY", "severity": "medium", "key_index": idx, "message": f"Key[{idx}] has unrecognized kty='{kty}'.", "remediation": "Use standard RSA, EC, or OKP key types."})

    if sig_keys == 1:
        _add_finding(findings, "JWKS-SINGLE-KEY", "low", "Only one signing key present; rotation overlap window is missing.", "Pre-publish the next signing key during rotation windows.")

    has_critical = any(f["severity"] == "critical" for f in findings)
    has_high = any(f["severity"] == "high" for f in findings)
    verdict = "block" if has_critical else ("warn" if has_high or findings else "pass")
    return {
        "total_keys": len(keys),
        "signing_keys": sig_keys,
        "kty_counts": kty_counts,
        "rotation_ready": sig_keys >= 2 and not any(f["id"] == "JWKS-DUPLICATE-KID" for f in findings),
        "verdict": verdict,
        "findings": findings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "decode_jwt":
            result = decode_jwt(args["token"])
        elif tool_name == "verify_jwt_hs":
            result = verify_jwt_hs(
                args["token"],
                args["secret"],
                allowed_algs=args.get("allowed_algs"),
                now=args.get("now"),
                leeway=int(args.get("leeway", 30)),
                issuer=args.get("issuer"),
                audience=args.get("audience"),
                max_ttl_seconds=args.get("max_ttl_seconds"),
            )
        elif tool_name == "validate_claims":
            result = validate_claims(
                args["claims"],
                now=args.get("now"),
                leeway=int(args.get("leeway", 30)),
                issuer=args.get("issuer"),
                audience=args.get("audience"),
                required_claims=args.get("required_claims"),
                max_ttl_seconds=args.get("max_ttl_seconds"),
            )
        elif tool_name == "audit_jwks":
            result = audit_jwks(args["jwks"])
        elif tool_name == "sign_jwt_hs":
            result = sign_jwt_hs(
                args["payload"],
                args["secret"],
                alg=str(args.get("alg", "HS256")),
                header=args.get("header"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline JWT/JWS and JWKS verifier")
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
