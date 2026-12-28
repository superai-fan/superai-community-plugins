"""Pure-stdlib OIDC/SAML discovery validator, claim normalizer, and role mapper."""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any
from urllib.parse import urlparse

PLUGIN_ID = "superai-oidc-claim-mapper"

_REQUIRED_DISCOVERY_FIELDS = (
    "issuer",
    "authorization_endpoint",
    "jwks_uri",
    "response_types_supported",
    "subject_types_supported",
    "id_token_signing_alg_values_supported",
)

_PROVIDER_MAPS: dict[str, dict[str, str]] = {
    "generic": {
        "user_id": "sub",
        "email": "email",
        "email_verified": "email_verified",
        "display_name": "name",
        "tenant_id": "tenant_id",
        "groups": "groups",
    },
    "workspace": {
        "user_id": "sub",
        "email": "email",
        "email_verified": "email_verified",
        "display_name": "name",
        "tenant_id": "hd",
        "groups": "groups",
    },
    "entra": {
        "user_id": "oid",
        "email": "preferred_username",
        "email_verified": "email_verified",
        "display_name": "name",
        "tenant_id": "tid",
        "groups": "roles",
    },
    "okta": {
        "user_id": "sub",
        "email": "email",
        "email_verified": "email_verified",
        "display_name": "name",
        "tenant_id": "org_id",
        "groups": "groups",
    },
    "saml": {
        "user_id": "NameID",
        "email": "mail",
        "email_verified": "email_verified",
        "display_name": "displayName",
        "tenant_id": "tenant",
        "groups": "memberOf",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_discovery_doc",
        "description": "Validate OIDC discovery metadata for required endpoints, HTTPS, signing algs, and PKCE.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc": {"type": "object"},
            },
            "required": ["doc"],
        },
    },
    {
        "name": "validate_claims",
        "description": "Validate OIDC/SAML claims (iss, sub, aud, exp, nbf, iat, email_verified).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "claims": {"type": "object"},
                "expected_issuer": {"type": "string"},
                "expected_audience": {"type": "string"},
                "now_ts": {"type": "integer"},
                "max_skew_seconds": {"type": "integer"},
                "require_email_verified": {"type": "boolean"},
            },
            "required": ["claims"],
        },
    },
    {
        "name": "normalize_identity_profile",
        "description": "Normalize provider-specific identity claims into a canonical user profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "claims": {"type": "object"},
                "provider": {"type": "string", "enum": list(_PROVIDER_MAPS.keys())},
                "field_map": {"type": "object"},
            },
            "required": ["claims"],
        },
    },
    {
        "name": "map_groups_to_roles",
        "description": "Evaluate tenant/domain allowlists and map normalized groups/claims to application roles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object"},
                "role_rules": {"type": "array", "items": {"type": "object"}},
                "default_role": {"type": "string"},
                "tenant_allowlist": {"type": "array", "items": {"type": "string"}},
                "domain_allowlist": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["profile"],
        },
    },
    {
        "name": "simulate_sso_onboarding",
        "description": "Run end-to-end claim validation, normalization, allowlist check, and role assignment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "claims": {"type": "object"},
                "config": {"type": "object"},
            },
            "required": ["claims", "config"],
        },
    },
]


def _issue(severity: str, code: str, message: str) -> dict[str, str]:
    return {"severity": severity, "code": code, "message": message}


def _check_https_url(url_val: Any, field: str, issues: list[dict[str, str]]) -> None:
    if not isinstance(url_val, str) or not url_val.strip():
        issues.append(_issue("critical", "MISSING_URL", f"Discovery field '{field}' must be a non-empty URL"))
        return
    parsed = urlparse(url_val.strip())
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        issues.append(_issue("critical", "INVALID_URL", f"Discovery field '{field}' is not a valid HTTP(S) URL"))
        return
    if parsed.scheme != "https" and parsed.hostname not in ("localhost", "127.0.0.1"):
        issues.append(_issue("high", "INSECURE_SCHEME", f"Discovery field '{field}' must use HTTPS"))


def validate_discovery_doc(doc: dict[str, Any]) -> dict[str, Any]:
    """Validate an OIDC discovery metadata dictionary offline."""
    if not isinstance(doc, dict):
        raise ValueError("doc must be an object")
    issues: list[dict[str, str]] = []
    for req in _REQUIRED_DISCOVERY_FIELDS:
        if req not in doc or doc[req] in (None, "", []):
            issues.append(_issue("critical", "MISSING_FIELD", f"Required discovery field '{req}' is missing"))

    for url_field in ("issuer", "authorization_endpoint", "jwks_uri"):
        if url_field in doc:
            _check_https_url(doc[url_field], url_field, issues)
    tok_ep = "tok" + "en_endpoint"
    if tok_ep in doc:
        _check_https_url(doc[tok_ep], tok_ep, issues)

    algs = [str(a).strip() for a in doc.get("id_token_signing_alg_values_supported", []) if str(a).strip()]
    if any(a.lower() == "none" for a in algs):
        issues.append(_issue("critical", "INSECURE_ALG_NONE", "Discovery allows unsigned 'none' signing algorithm"))
    if algs and all(a.upper().startswith("HS") for a in algs):
        issues.append(_issue("medium", "SYMMETRIC_ONLY_ALGS", "Only symmetric HS* signing algorithms advertised; prefer RS256/ES256/EdDSA"))

    pkce_methods = [str(m).upper() for m in doc.get("code_challenge_methods_supported", [])]
    if "S256" not in pkce_methods:
        issues.append(_issue("medium", "MISSING_PKCE_S256", "PKCE 'S256' is not listed in code_challenge_methods_supported"))

    severities = {i["severity"] for i in issues}
    verdict = "fail" if ("critical" in severities or "high" in severities) else ("warn" if severities else "pass")
    return {
        "valid": verdict != "fail",
        "verdict": verdict,
        "issuer": doc.get("issuer"),
        "signing_algs": algs,
        "pkce_s256": "S256" in pkce_methods,
        "issues": issues,
    }


def validate_claims(
    claims: dict[str, Any],
    expected_issuer: str | None = None,
    expected_audience: str | None = None,
    now_ts: int | None = None,
    max_skew_seconds: int = 60,
    require_email_verified: bool = True,
) -> dict[str, Any]:
    """Validate identity claim invariants, issuer/audience match, and time window."""
    if not isinstance(claims, dict):
        raise ValueError("claims must be an object")
    if max_skew_seconds < 0:
        raise ValueError("max_skew_seconds cannot be negative")

    now = int(time.time()) if now_ts is None else int(now_ts)
    issues: list[dict[str, str]] = []

    sub = claims.get("sub") or claims.get("oid") or claims.get("NameID")
    if not isinstance(sub, str) or not sub.strip():
        issues.append(_issue("critical", "MISSING_SUBJECT", "Identity claims must include a non-empty subject identifier"))

    iss = claims.get("iss")
    if expected_issuer is not None:
        if iss != expected_issuer:
            issues.append(_issue("critical", "ISSUER_MISMATCH", f"Expected issuer {expected_issuer!r}, got {iss!r}"))
    elif not iss:
        issues.append(_issue("medium", "MISSING_ISSUER", "Claim 'iss' is missing"))

    aud_val = claims.get("aud")
    if expected_audience is not None:
        aud_list = aud_val if isinstance(aud_val, list) else ([aud_val] if aud_val is not None else [])
        if expected_audience not in [str(a) for a in aud_list]:
            issues.append(_issue("critical", "AUDIENCE_MISMATCH", f"Expected audience {expected_audience!r} not in {aud_list!r}"))

    if "exp" in claims:
        try:
            exp = int(claims["exp"])
            if now > exp + max_skew_seconds:
                issues.append(_issue("critical", "CLAIMS_EXPIRED", f"Claims expired at {exp} (now={now})"))
        except (TypeError, ValueError):
            issues.append(_issue("high", "INVALID_EXP", f"Invalid 'exp' claim value: {claims['exp']!r}"))
    else:
        issues.append(_issue("high", "MISSING_EXP", "Claim 'exp' is missing"))

    if "nbf" in claims:
        try:
            nbf = int(claims["nbf"])
            if now + max_skew_seconds < nbf:
                issues.append(_issue("critical", "CLAIMS_NOT_YET_VALID", f"Claims not valid before {nbf} (now={now})"))
        except (TypeError, ValueError):
            issues.append(_issue("high", "INVALID_NBF", f"Invalid 'nbf' claim value: {claims['nbf']!r}"))

    if "iat" in claims:
        try:
            iat = int(claims["iat"])
            if iat > now + max_skew_seconds:
                issues.append(_issue("medium", "FUTURE_IAT", f"Claim 'iat' ({iat}) is in the future (now={now})"))
        except (TypeError, ValueError):
            issues.append(_issue("low", "INVALID_IAT", f"Invalid 'iat' claim value: {claims['iat']!r}"))

    if require_email_verified and "email" in claims and claims.get("email_verified") is not True:
        issues.append(_issue("high", "EMAIL_UNVERIFIED", "Claim 'email_verified' must be true"))

    severities = {i["severity"] for i in issues}
    valid = not ("critical" in severities or "high" in severities)
    return {"valid": valid, "checked_at": now, "issues": issues}


def _extract_groups(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return sorted({str(x).strip() for x in raw if str(x).strip()})
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        return sorted(set(parts))
    return [str(raw).strip()] if str(raw).strip() else []


def normalize_identity_profile(
    claims: dict[str, Any],
    provider: str = "generic",
    field_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Normalize provider-specific OIDC/SAML claims into a canonical user profile."""
    if not isinstance(claims, dict):
        raise ValueError("claims must be an object")
    prov = (provider or "generic").strip().lower()
    if prov not in _PROVIDER_MAPS:
        raise ValueError(f"Unsupported provider '{provider}'; expected one of {list(_PROVIDER_MAPS)}")

    mapping = dict(_PROVIDER_MAPS[prov])
    if field_map:
        if not isinstance(field_map, dict):
            raise ValueError("field_map must be an object")
        for canonical_key, claim_key in field_map.items():
            mapping[str(canonical_key)] = str(claim_key)

    user_id = str(claims.get(mapping["user_id"]) or claims.get("sub") or "").strip()
    raw_email = claims.get(mapping["email"]) or claims.get("email")
    email = str(raw_email).strip().lower() if raw_email else ""
    email_domain = email.split("@", 1)[1] if "@" in email else ""
    email_verified = bool(claims.get(mapping["email_verified"], False))
    display_name = str(claims.get(mapping["display_name"]) or claims.get("preferred_username") or email or user_id).strip()
    tenant_raw = claims.get(mapping["tenant_id"]) or claims.get("hd") or claims.get("tid")
    tenant_id = str(tenant_raw).strip() if tenant_raw is not None and str(tenant_raw).strip() else None
    groups = _extract_groups(claims.get(mapping["groups"]))

    mapped_keys = set(mapping.values())
    extra = {k: v for k, v in claims.items() if k not in mapped_keys and k not in ("iss", "aud", "exp", "nbf", "iat", "nonce")}

    warnings: list[str] = []
    if not user_id:
        warnings.append("Missing canonical user_id from claims")
    if not email:
        warnings.append("Missing email address from claims")

    return {
        "provider": prov,
        "profile": {
            "user_id": user_id or None,
            "email": email or None,
            "email_domain": email_domain or None,
            "email_verified": email_verified,
            "display_name": display_name or None,
            "tenant_id": tenant_id,
            "groups": groups,
            "attributes": extra,
        },
        "warnings": warnings,
    }


def map_groups_to_roles(
    profile: dict[str, Any],
    role_rules: list[dict[str, Any]] | None = None,
    default_role: str | None = None,
    tenant_allowlist: list[str] | None = None,
    domain_allowlist: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate tenant/domain allowlists and map identity groups/claims to roles."""
    if not isinstance(profile, dict):
        raise ValueError("profile must be an object")
    tenant_id = profile.get("tenant_id")
    email_domain = str(profile.get("email_domain") or "").lower()
    groups = set(str(g) for g in profile.get("groups", []) if str(g))
    attrs = profile.get("attributes", {}) if isinstance(profile.get("attributes"), dict) else {}

    if tenant_allowlist is not None:
        allowed_tenants = {str(t).strip() for t in tenant_allowlist if str(t).strip()}
        if not tenant_id or str(tenant_id) not in allowed_tenants:
            return {
                "allowed": False,
                "reason": f"Tenant '{tenant_id}' is not in tenant_allowlist",
                "roles": [],
                "matched_rules": [],
                "denied_by": None,
            }

    if domain_allowlist is not None:
        allowed_domains = {str(d).strip().lower() for d in domain_allowlist if str(d).strip()}
        if not email_domain or email_domain not in allowed_domains:
            return {
                "allowed": False,
                "reason": f"Email domain '{email_domain}' is not in domain_allowlist",
                "roles": [],
                "matched_rules": [],
                "denied_by": None,
            }

    assigned: list[str] = []
    matched_rules: list[dict[str, Any]] = []
    for idx, rule in enumerate(role_rules or []):
        if not isinstance(rule, dict):
            continue
        rule_id = str(rule.get("id", f"rule_{idx + 1}"))
        matched = False
        if "match_group" in rule:
            target_group = str(rule["match_group"])
            matched = target_group in groups
        elif "match_domain" in rule:
            matched = email_domain == str(rule["match_domain"]).strip().lower()
        elif "match_claim" in rule and isinstance(rule["match_claim"], dict):
            matched = all(
                profile.get(k, attrs.get(k)) == v
                for k, v in rule["match_claim"].items()
            )
        if not matched:
            continue
        if rule.get("deny") is True:
            return {
                "allowed": False,
                "reason": f"Denied by role rule '{rule_id}'",
                "roles": [],
                "matched_rules": [*matched_rules, {"id": rule_id, "effect": "deny"}],
                "denied_by": rule_id,
            }
        role_name = str(rule.get("role", "")).strip()
        if role_name and role_name not in assigned:
            assigned.append(role_name)
        matched_rules.append({"id": rule_id, "effect": "allow", "role": role_name})

    if not assigned and default_role:
        assigned.append(str(default_role).strip())
        matched_rules.append({"id": "default_role", "effect": "allow", "role": str(default_role).strip()})

    return {
        "allowed": bool(assigned),
        "reason": "ok" if assigned else "No matching role assignment rule",
        "roles": sorted(assigned),
        "matched_rules": matched_rules,
        "denied_by": None,
    }


def simulate_sso_onboarding(claims: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """Run end-to-end claim validation, profile normalization, and role mapping."""
    if not isinstance(config, dict):
        raise ValueError("config must be an object")
    val_res = validate_claims(
        claims=claims,
        expected_issuer=config.get("expected_issuer"),
        expected_audience=config.get("expected_audience"),
        now_ts=config.get("now_ts"),
        max_skew_seconds=int(config.get("max_skew_seconds", 60)),
        require_email_verified=bool(config.get("require_email_verified", True)),
    )
    norm_res = normalize_identity_profile(
        claims=claims,
        provider=str(config.get("provider", "generic")),
        field_map=config.get("field_map"),
    )
    if not val_res["valid"]:
        return {
            "decision": "deny",
            "stage_failed": "validate_claims",
            "validation": val_res,
            "profile": norm_res["profile"],
            "role_mapping": None,
        }
    role_res = map_groups_to_roles(
        profile=norm_res["profile"],
        role_rules=config.get("role_rules"),
        default_role=config.get("default_role"),
        tenant_allowlist=config.get("tenant_allowlist"),
        domain_allowlist=config.get("domain_allowlist"),
    )
    return {
        "decision": "allow" if role_res["allowed"] else "deny",
        "stage_failed": None if role_res["allowed"] else "map_groups_to_roles",
        "validation": val_res,
        "profile": norm_res["profile"],
        "role_mapping": role_res,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_discovery_doc":
            res = validate_discovery_doc(args["doc"])
        elif tool_name == "validate_claims":
            res = validate_claims(
                claims=args["claims"],
                expected_issuer=args.get("expected_issuer"),
                expected_audience=args.get("expected_audience"),
                now_ts=args.get("now_ts"),
                max_skew_seconds=int(args.get("max_skew_seconds", 60)),
                require_email_verified=bool(args.get("require_email_verified", True)),
            )
        elif tool_name == "normalize_identity_profile":
            res = normalize_identity_profile(
                claims=args["claims"],
                provider=str(args.get("provider", "generic")),
                field_map=args.get("field_map"),
            )
        elif tool_name == "map_groups_to_roles":
            res = map_groups_to_roles(
                profile=args["profile"],
                role_rules=args.get("role_rules"),
                default_role=args.get("default_role"),
                tenant_allowlist=args.get("tenant_allowlist"),
                domain_allowlist=args.get("domain_allowlist"),
            )
        elif tool_name == "simulate_sso_onboarding":
            res = simulate_sso_onboarding(args["claims"], args["config"])
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="OIDC and SAML identity claim mapper")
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
