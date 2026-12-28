"""Pure-stdlib offline OIDC/OAuth token-lifecycle, rotation, and revocation auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-oidc-token-policy"

_TTL_CEILINGS: dict[str, dict[str, int]] = {
    "public": {"access": 900, "id": 900, "refresh": 604800, "auth_code": 60},
    "confidential": {"access": 3600, "id": 3600, "refresh": 2592000, "auth_code": 120},
    "machine": {"access": 3600, "id": 0, "refresh": 0, "auth_code": 0},
}
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

_BASELINES: dict[str, dict[str, Any]] = {
    "standard": {
        "client_type": "confidential",
        "access_ttl_seconds": 1800,
        "id_ttl_seconds": 1800,
        "refresh_ttl_seconds": 1209600,
        "auth_code_ttl_seconds": 60,
        "refresh_rotation": True,
        "reuse_detection": True,
        "pkce_required": True,
        "pkce_method": "S256",
        "require_audience_binding": True,
        "require_nonce": True,
        "clock_skew_seconds": 60,
        "signing_algs": ["RS256", "ES256"],
        "revocation_enabled": True,
        "backchannel_logout": True,
        "jwks_cache_seconds": 3600,
    },
    "high_security": {
        "client_type": "public",
        "access_ttl_seconds": 300,
        "id_ttl_seconds": 300,
        "refresh_ttl_seconds": 86400,
        "auth_code_ttl_seconds": 30,
        "refresh_rotation": True,
        "reuse_detection": True,
        "pkce_required": True,
        "pkce_method": "S256",
        "require_audience_binding": True,
        "require_nonce": True,
        "sender_constrained": True,
        "clock_skew_seconds": 30,
        "signing_algs": ["ES256", "EdDSA"],
        "revocation_enabled": True,
        "backchannel_logout": True,
        "jwks_cache_seconds": 900,
    },
    "m2m": {
        "client_type": "machine",
        "access_ttl_seconds": 900,
        "id_ttl_seconds": 0,
        "refresh_ttl_seconds": 0,
        "auth_code_ttl_seconds": 0,
        "refresh_rotation": False,
        "reuse_detection": False,
        "pkce_required": False,
        "require_audience_binding": True,
        "require_nonce": False,
        "clock_skew_seconds": 30,
        "signing_algs": ["ES256", "PS256"],
        "revocation_enabled": True,
        "backchannel_logout": False,
        "jwks_cache_seconds": 1800,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_token_policy",
        "description": "Audit a complete OIDC/OAuth token-lifecycle policy object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "check_token_lifetimes",
        "description": "Check access, ID, refresh, and auth-code TTLs against client-type ceilings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_type": {"type": "string", "enum": ["public", "confidential", "machine"]},
                "access_ttl_seconds": {"type": "integer"},
                "id_ttl_seconds": {"type": "integer"},
                "refresh_ttl_seconds": {"type": "integer"},
                "auth_code_ttl_seconds": {"type": "integer"},
            },
            "required": ["client_type", "access_ttl_seconds"],
        },
    },
    {
        "name": "audit_revocation_setup",
        "description": "Audit revocation endpoint, back-channel logout, and JWKS cache TTL settings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config": {"type": "object"},
            },
            "required": ["config"],
        },
    },
    {
        "name": "evaluate_id_token_claims",
        "description": "Validate OIDC ID token claims for nonce, audience, azp, issuer, and TTL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "claims": {"type": "object"},
                "expected_issuer": {"type": "string"},
                "expected_client_id": {"type": "string"},
                "expected_nonce": {"type": "string"},
            },
            "required": ["claims"],
        },
    },
    {
        "name": "recommend_oidc_baseline",
        "description": "Return a hardened OIDC token-policy baseline for standard, high_security, or m2m.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": ["standard", "high_security", "m2m"]},
            },
            "required": ["tier"],
        },
    },
]


def _score(findings: list[dict[str, str]]) -> dict[str, Any]:
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    penalty = 0
    for f in findings:
        sev = f["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        penalty += _SEV_WEIGHT.get(sev, 5)
    penalty = min(100, penalty)
    verdict = "block" if counts["critical"] > 0 or penalty >= 45 else ("warn" if findings else "pass")
    return {
        "compliance_score": max(0, 100 - penalty),
        "severity_counts": counts,
        "findings_count": len(findings),
        "verdict": verdict,
        "findings": findings,
    }


def check_token_lifetimes(
    client_type: str,
    access_ttl_seconds: int,
    id_ttl_seconds: int = 0,
    refresh_ttl_seconds: int = 0,
    auth_code_ttl_seconds: int = 0,
) -> dict[str, Any]:
    """Evaluate token TTLs against recommended ceilings for the client type."""
    ctype = client_type.strip().lower()
    if ctype not in _TTL_CEILINGS:
        raise ValueError(f"Unsupported client_type '{client_type}'. Expected one of {sorted(_TTL_CEILINGS)}")
    caps = _TTL_CEILINGS[ctype]
    findings: list[dict[str, str]] = []

    if access_ttl_seconds <= 0:
        findings.append({"rule_id": "OIDC-ACCESS-NO-EXP", "severity": "critical", "message": "Access token TTL must be positive."})
    elif access_ttl_seconds > caps["access"]:
        sev = "high" if access_ttl_seconds > caps["access"] * 4 else "medium"
        findings.append({"rule_id": "OIDC-ACCESS-TTL-HIGH", "severity": sev, "message": f"Access token TTL ({access_ttl_seconds}s) exceeds {ctype} ceiling ({caps['access']}s)."})

    if ctype != "machine" and id_ttl_seconds > caps["id"]:
        findings.append({"rule_id": "OIDC-ID-TTL-HIGH", "severity": "medium", "message": f"ID token TTL ({id_ttl_seconds}s) exceeds {ctype} ceiling ({caps['id']}s)."})

    if ctype == "machine" and refresh_ttl_seconds > 0:
        findings.append({"rule_id": "OIDC-M2M-REFRESH", "severity": "medium", "message": "Machine clients should re-authenticate via client credentials instead of refresh tokens."})
    elif ctype != "machine" and refresh_ttl_seconds > caps["refresh"]:
        findings.append({"rule_id": "OIDC-REFRESH-TTL-HIGH", "severity": "high", "message": f"Refresh token TTL ({refresh_ttl_seconds}s) exceeds {ctype} ceiling ({caps['refresh']}s)."})

    if ctype != "machine" and auth_code_ttl_seconds > caps["auth_code"]:
        findings.append({"rule_id": "OIDC-AUTHCODE-TTL-HIGH", "severity": "medium", "message": f"Auth code TTL ({auth_code_ttl_seconds}s) exceeds {ctype} ceiling ({caps['auth_code']}s)."})

    res = _score(findings)
    res["client_type"] = ctype
    res["ceilings"] = dict(caps)
    return res


def audit_revocation_setup(config: dict[str, Any]) -> dict[str, Any]:
    """Audit token revocation, logout, and JWKS cache settings."""
    if not isinstance(config, dict):
        raise ValueError("config must be an object")
    findings: list[dict[str, str]] = []
    if not config.get("revocation_enabled", False):
        findings.append({"rule_id": "REV-DISABLED", "severity": "high", "message": "Token revocation (RFC 7009) is not enabled."})
    if not config.get("backchannel_logout", False) and str(config.get("client_type", "confidential")).lower() != "machine":
        findings.append({"rule_id": "REV-NO-BACKCHANNEL-LOGOUT", "severity": "medium", "message": "Back-channel logout is disabled; sessions may linger after sign-out."})
    cache_s = config.get("jwks_cache_seconds")
    if isinstance(cache_s, int) and cache_s > 86400:
        findings.append({"rule_id": "REV-JWKS-CACHE-LONG", "severity": "medium", "message": f"JWKS cache TTL ({cache_s}s) exceeds 24h, slowing emergency key rotation."})
    if config.get("reuse_detection") is False and config.get("refresh_rotation") is True:
        findings.append({"rule_id": "REV-NO-REUSE-DETECTION", "severity": "high", "message": "Refresh rotation enabled without token-family reuse detection."})
    return _score(findings)


def audit_token_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit a complete OIDC/OAuth token-lifecycle policy document."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    ctype = str(policy.get("client_type", "confidential")).strip().lower()
    lt = check_token_lifetimes(
        client_type=ctype,
        access_ttl_seconds=int(policy.get("access_ttl_seconds", 0)),
        id_ttl_seconds=int(policy.get("id_ttl_seconds", 0)),
        refresh_ttl_seconds=int(policy.get("refresh_ttl_seconds", 0)),
        auth_code_ttl_seconds=int(policy.get("auth_code_ttl_seconds", 0)),
    )
    rev = audit_revocation_setup(policy)
    findings = list(lt["findings"]) + list(rev["findings"])

    if ctype != "machine":
        if not policy.get("pkce_required", False):
            sev = "critical" if ctype == "public" else "high"
            findings.append({"rule_id": "OIDC-NO-PKCE", "severity": sev, "message": f"PKCE is not required for {ctype} client."})
        elif str(policy.get("pkce_method", "S256")).upper() != "S256":
            findings.append({"rule_id": "OIDC-WEAK-PKCE", "severity": "high", "message": "PKCE must enforce S256 (reject plain)."})
        if policy.get("refresh_ttl_seconds", 0) > 0 and not policy.get("refresh_rotation", False):
            findings.append({"rule_id": "OIDC-NO-REFRESH-ROTATION", "severity": "high", "message": "Long-lived refresh tokens lack rotation."})
        if not policy.get("require_nonce", False):
            findings.append({"rule_id": "OIDC-NO-NONCE", "severity": "medium", "message": "ID token nonce verification is disabled (replay risk)."})

    if not policy.get("require_audience_binding", False):
        findings.append({"rule_id": "OIDC-NO-AUD-BINDING", "severity": "high", "message": "Audience ('aud') validation is not enforced."})

    skew = int(policy.get("clock_skew_seconds", 0))
    if skew > 300:
        findings.append({"rule_id": "OIDC-EXCESSIVE-SKEW", "severity": "medium", "message": f"Clock skew tolerance ({skew}s) exceeds 300s ceiling."})

    algs = [str(a).strip() for a in (policy.get("signing_algs") or [])]
    if any(a.lower() == "none" for a in algs):
        findings.append({"rule_id": "OIDC-ALG-NONE", "severity": "critical", "message": "Policy allows insecure signing algorithm 'none'."})
    elif any(a.upper().startswith("HS") for a in algs) and ctype == "public":
        findings.append({"rule_id": "OIDC-HS-PUBLIC", "severity": "high", "message": "Symmetric HS* signing is unsafe for public clients."})

    res = _score(findings)
    res["client_type"] = ctype
    return res


def evaluate_id_token_claims(
    claims: dict[str, Any],
    expected_issuer: str | None = None,
    expected_client_id: str | None = None,
    expected_nonce: str | None = None,
) -> dict[str, Any]:
    """Validate OIDC ID token claims per Core 1.0."""
    if not isinstance(claims, dict):
        raise ValueError("claims must be an object")
    findings: list[dict[str, str]] = []
    for req in ("iss", "sub", "aud", "exp", "iat"):
        if req not in claims or claims[req] in (None, ""):
            findings.append({"rule_id": f"ID-MISSING-{req.upper()}", "severity": "high", "message": f"ID token omits required claim '{req}'."})
    if expected_issuer and claims.get("iss") != expected_issuer:
        findings.append({"rule_id": "ID-ISS-MISMATCH", "severity": "critical", "message": "ID token 'iss' does not match expected issuer."})
    if expected_client_id:
        aud = claims.get("aud")
        ok_aud = (aud == expected_client_id) if isinstance(aud, str) else (isinstance(aud, list) and expected_client_id in aud)
        if not ok_aud:
            findings.append({"rule_id": "ID-AUD-MISMATCH", "severity": "critical", "message": "ID token 'aud' does not include expected client_id."})
        if isinstance(aud, list) and len(aud) > 1 and claims.get("azp") != expected_client_id:
            findings.append({"rule_id": "ID-AZP-MISMATCH", "severity": "high", "message": "Multi-audience ID token requires 'azp' matching expected client_id."})
    if expected_nonce is not None and claims.get("nonce") != expected_nonce:
        findings.append({"rule_id": "ID-NONCE-MISMATCH", "severity": "critical", "message": "ID token 'nonce' mismatch (potential replay)."})
    if isinstance(claims.get("exp"), (int, float)) and isinstance(claims.get("iat"), (int, float)):
        if claims["exp"] - claims["iat"] > 3600:
            findings.append({"rule_id": "ID-LONG-TTL", "severity": "medium", "message": "ID token lifetime exceeds 3600 seconds."})
    return _score(findings)


def recommend_oidc_baseline(tier: str = "standard") -> dict[str, Any]:
    """Return a hardened OIDC token policy baseline."""
    key = tier.strip().lower()
    if key not in _BASELINES:
        raise ValueError(f"Unsupported tier '{tier}'. Expected one of {sorted(_BASELINES)}")
    pol = json.loads(json.dumps(_BASELINES[key]))
    return {"tier": key, "policy": pol, "audit": audit_token_policy(pol)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_token_policy":
            result = audit_token_policy(args["policy"])
        elif tool_name == "check_token_lifetimes":
            result = check_token_lifetimes(
                str(args["client_type"]),
                int(args["access_ttl_seconds"]),
                id_ttl_seconds=int(args.get("id_ttl_seconds", 0)),
                refresh_ttl_seconds=int(args.get("refresh_ttl_seconds", 0)),
                auth_code_ttl_seconds=int(args.get("auth_code_ttl_seconds", 0)),
            )
        elif tool_name == "audit_revocation_setup":
            result = audit_revocation_setup(args["config"])
        elif tool_name == "evaluate_id_token_claims":
            result = evaluate_id_token_claims(
                args["claims"],
                expected_issuer=args.get("expected_issuer"),
                expected_client_id=args.get("expected_client_id"),
                expected_nonce=args.get("expected_nonce"),
            )
        elif tool_name == "recommend_oidc_baseline":
            result = recommend_oidc_baseline(str(args.get("tier", "standard")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="OIDC token policy auditor")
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
