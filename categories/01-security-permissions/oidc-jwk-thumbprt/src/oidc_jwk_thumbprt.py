"""Pure-stdlib RFC 7638 JWK Thumbprint calculator and RFC 7517 JWKS validator."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-oidc-jwk-thumbprt"

PRIVATE_FIELDS = {"d", "p", "q", "dp", "dq", "qi", "oth", "k"}
REQUIRED_MEMBERS = {
    "RSA": ("e", "kty", "n"),
    "EC": ("crv", "kty", "x", "y"),
    "OKP": ("crv", "kty", "x"),
}
ALLOWED_EC_CURVES = {"P-256", "P-384", "P-521"}
ALLOWED_OKP_CURVES = {"Ed25519", "Ed448", "X25519", "X448"}
SIGNING_ALGS = {"RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512", "EdDSA"}

TOOL_SPEC = [
    {
        "name": "compute_jwk_thumbprint",
        "description": "Compute RFC 7638 SHA-256 base64url thumbprint for a public RSA, EC, or OKP JWK.",
        "input_schema": {
            "type": "object",
            "properties": {
                "jwk": {"type": "object"},
                "hash_alg": {"type": "string"},
            },
            "required": ["jwk"],
        },
    },
    {
        "name": "canonicalize_jwk",
        "description": "Return the exact RFC 7638 canonical JSON string with sorted required public members.",
        "input_schema": {
            "type": "object",
            "properties": {
                "jwk": {"type": "object"},
            },
            "required": ["jwk"],
        },
    },
    {
        "name": "validate_jwks",
        "description": "Validate an RFC 7517 JWKS dict for private fields, duplicate kids, weak params, and alg mismatch.",
        "input_schema": {
            "type": "object",
            "properties": {
                "jwks": {"type": "object"},
                "min_rsa_bits": {"type": "integer"},
                "require_kid": {"type": "boolean"},
            },
            "required": ["jwks"],
        },
    },
    {
        "name": "diff_jwks_rotation",
        "description": "Compare previous and current JWKS documents to verify safe overlapping key rotation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "previous_jwks": {"type": "object"},
                "current_jwks": {"type": "object"},
            },
            "required": ["previous_jwks", "current_jwks"],
        },
    },
    {
        "name": "find_jwk",
        "description": "Find matching public JWK entries inside a JWKS by kid or RFC 7638 thumbprint.",
        "input_schema": {
            "type": "object",
            "properties": {
                "jwks": {"type": "object"},
                "kid": {"type": "string"},
                "thumbprint": {"type": "string"},
            },
            "required": ["jwks"],
        },
    },
]


def _b64url_decode_len(val: str) -> int | None:
    if not isinstance(val, str) or not val:
        return None
    pad = "=" * ((4 - len(val) % 4) % 4)
    try:
        raw = base64.urlsafe_b64decode(val + pad)
        return len(raw)
    except (ValueError, TypeError):
        return None


def _canonical_dict(jwk: Any) -> dict[str, str]:
    if not isinstance(jwk, dict):
        raise ValueError("'jwk' must be a JSON object.")
    leaked = sorted(PRIVATE_FIELDS & set(jwk.keys()))
    if leaked:
        raise ValueError(f"Private/symmetric JWK member(s) rejected: {', '.join(leaked)}.")
    kty = str(jwk.get("kty") or "").strip()
    if kty not in REQUIRED_MEMBERS:
        raise ValueError(f"Unsupported public JWK kty '{kty}'. Expected one of {sorted(REQUIRED_MEMBERS)}.")
    req = REQUIRED_MEMBERS[kty]
    canon: dict[str, str] = {}
    for member in req:
        val = jwk.get(member)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"Missing required {kty} JWK member '{member}'.")
        canon[member] = val.strip()
    return canon


def canonicalize_jwk(args: dict[str, Any]) -> dict[str, Any]:
    canon = _canonical_dict(args.get("jwk"))
    serialized = json.dumps(canon, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return {
        "kty": canon["kty"],
        "canonical_json": serialized,
        "required_members": sorted(canon.keys()),
    }


def compute_jwk_thumbprint(args: dict[str, Any]) -> dict[str, Any]:
    canon_res = canonicalize_jwk(args)
    hash_alg = str(args.get("hash_alg") or "sha256").strip().lower()
    if hash_alg not in ("sha256", "sha384", "sha512"):
        raise ValueError(f"Unsupported hash_alg '{hash_alg}'. Expected sha256, sha384, or sha512.")

    digest = getattr(hashlib, hash_alg)(canon_res["canonical_json"].encode("utf-8")).digest()
    thumbprint = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return {
        "kty": canon_res["kty"],
        "hash_alg": hash_alg,
        "thumbprint": thumbprint,
        "thumbprint_uri": f"urn:ietf:params:oauth:jwk-thumbprint:{'sha-256' if hash_alg == 'sha256' else hash_alg}:{thumbprint}",
        "canonical_json": canon_res["canonical_json"],
    }


def validate_jwks(args: dict[str, Any]) -> dict[str, Any]:
    jwks = args.get("jwks")
    if not isinstance(jwks, dict) or not isinstance(jwks.get("keys"), list):
        raise ValueError("'jwks' must be an object with a 'keys' list.")
    min_rsa_bits = int(args.get("min_rsa_bits", 2048))
    require_kid = bool(args.get("require_kid", True))

    findings: list[dict[str, Any]] = []
    seen_kids: set[str] = set()
    seen_fps: set[str] = set()
    key_summaries: list[dict[str, Any]] = []

    for idx, jwk in enumerate(jwks["keys"]):
        if not isinstance(jwk, dict):
            findings.append({"index": idx, "code": "INVALID_KEY_ENTRY", "severity": "error", "message": "JWK entry must be an object."})
            continue
        kid = str(jwk.get("kid") or "").strip()
        if require_kid and not kid:
            findings.append({"index": idx, "code": "MISSING_KID", "severity": "warning", "message": "Public JWK omits 'kid' header identifier."})
        elif kid:
            if kid in seen_kids:
                findings.append({"index": idx, "kid": kid, "code": "DUPLICATE_KID", "severity": "error", "message": f"Duplicate kid '{kid}' detected."})
            seen_kids.add(kid)

        leaked = sorted(PRIVATE_FIELDS & set(jwk.keys()))
        if leaked:
            findings.append({"index": idx, "kid": kid or None, "code": "PRIVATE_MATERIAL_PRESENT", "severity": "critical", "message": f"JWKS must never publish private/symmetric field(s): {', '.join(leaked)}."})
            continue

        try:
            tp = compute_jwk_thumbprint({"jwk": jwk})
        except ValueError as exc:
            findings.append({"index": idx, "kid": kid or None, "code": "INVALID_JWK", "severity": "error", "message": str(exc)})
            continue

        fp = tp["thumbprint"]
        if fp in seen_fps:
            findings.append({"index": idx, "kid": kid or None, "code": "DUPLICATE_THUMBPRINT", "severity": "warning", "message": "Duplicate public key material found in JWKS."})
        seen_fps.add(fp)

        kty = jwk["kty"]
        crv = str(jwk.get("crv") or "")
        alg = str(jwk.get("alg") or "")
        use = str(jwk.get("use") or "")

        if kty == "RSA":
            n_bytes = _b64url_decode_len(jwk["n"])
            if n_bytes is None:
                findings.append({"index": idx, "kid": kid or None, "code": "INVALID_MODULUS", "severity": "error", "message": "RSA modulus 'n' is not valid base64url."})
            elif n_bytes * 8 < min_rsa_bits:
                findings.append({"index": idx, "kid": kid or None, "code": "WEAK_RSA_KEY", "severity": "high", "message": f"RSA modulus ~{n_bytes * 8} bits < minimum {min_rsa_bits}."})
        elif kty == "EC" and crv not in ALLOWED_EC_CURVES:
            findings.append({"index": idx, "kid": kid or None, "code": "UNSUPPORTED_EC_CURVE", "severity": "high", "message": f"Curve '{crv}' not in recommended set {sorted(ALLOWED_EC_CURVES)}."})
        elif kty == "OKP" and crv not in ALLOWED_OKP_CURVES:
            findings.append({"index": idx, "kid": kid or None, "code": "UNSUPPORTED_OKP_CURVE", "severity": "high", "message": f"Curve '{crv}' not in recommended set {sorted(ALLOWED_OKP_CURVES)}."})

        if alg and alg not in SIGNING_ALGS:
            findings.append({"index": idx, "kid": kid or None, "code": "WEAK_OR_UNKNOWN_ALG", "severity": "high", "message": f"Algorithm '{alg}' not in approved asymmetric signing set."})
        if use and use not in ("sig", "enc"):
            findings.append({"index": idx, "kid": kid or None, "code": "INVALID_USE", "severity": "warning", "message": f"Unexpected JWK use '{use}'."})

        key_summaries.append({"index": idx, "kid": kid or None, "kty": kty, "alg": alg or None, "use": use or None, "thumbprint": fp})

    blocking = sum(1 for f in findings if f["severity"] in ("critical", "high", "error"))
    return {
        "key_count": len(jwks["keys"]),
        "valid_key_count": len(key_summaries),
        "finding_count": len(findings),
        "blocking_count": blocking,
        "valid": blocking == 0,
        "keys": key_summaries,
        "findings": findings,
    }


def diff_jwks_rotation(args: dict[str, Any]) -> dict[str, Any]:
    prev_res = validate_jwks({"jwks": args.get("previous_jwks")})
    curr_res = validate_jwks({"jwks": args.get("current_jwks")})
    prev_map = {k["thumbprint"]: k for k in prev_res["keys"]}
    curr_map = {k["thumbprint"]: k for k in curr_res["keys"]}

    added = sorted(set(curr_map.keys()) - set(prev_map.keys()))
    removed = sorted(set(prev_map.keys()) - set(curr_map.keys()))
    retained = sorted(set(prev_map.keys()) & set(curr_map.keys()))

    safe_rollover = bool(retained) or not prev_map
    status = "safe_overlap" if (added and retained) else ("abrupt_swap" if (added and removed and not retained) else ("retired" if removed else "unchanged"))
    return {
        "status": status,
        "safe_rollover": safe_rollover,
        "added_count": len(added),
        "removed_count": len(removed),
        "retained_count": len(retained),
        "added_thumbprints": added,
        "removed_thumbprints": removed,
        "retained_thumbprints": retained,
    }


def find_jwk(args: dict[str, Any]) -> dict[str, Any]:
    jwks = args.get("jwks")
    if not isinstance(jwks, dict) or not isinstance(jwks.get("keys"), list):
        raise ValueError("'jwks' must be an object with a 'keys' list.")
    kid_q = str(args.get("kid") or "").strip()
    tp_q = str(args.get("thumbprint") or "").strip()
    if not kid_q and not tp_q:
        raise ValueError("Provide at least one of 'kid' or 'thumbprint'.")

    matches = []
    for idx, jwk in enumerate(jwks["keys"]):
        if not isinstance(jwk, dict):
            continue
        kid = str(jwk.get("kid") or "").strip()
        try:
            fp = compute_jwk_thumbprint({"jwk": jwk})["thumbprint"]
        except ValueError:
            continue
        if (kid_q and kid == kid_q) or (tp_q and fp == tp_q):
            matches.append({"index": idx, "kid": kid or None, "kty": jwk.get("kty"), "thumbprint": fp, "jwk": jwk})

    return {"match_count": len(matches), "found": len(matches) > 0, "matches": matches}


_HANDLERS = {
    "compute_jwk_thumbprint": compute_jwk_thumbprint,
    "canonicalize_jwk": canonicalize_jwk,
    "validate_jwks": validate_jwks,
    "diff_jwks_rotation": diff_jwks_rotation,
    "find_jwk": find_jwk,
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
    parser = argparse.ArgumentParser(description="RFC 7638 JWK thumbprint and JWKS auditor CLI.")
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
