"""Offline authentication and session architecture review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-auth-design-skill"

_DEPRECATED_GRANTS = {"implicit", "password", "ropc"}
_VALID_SAMESITE = {"lax", "strict"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_oidc_pkce",
        "description": "Audit OAuth/OIDC grant type, PKCE S256, state/nonce, and redirect URI matching.",
        "input_schema": {
            "type": "object",
            "properties": {
                "grant_type": {"type": "string"},
                "pkce_method": {"type": "string"},
                "validates_state": {"type": "boolean"},
                "validates_nonce": {"type": "boolean"},
                "exact_redirect_uri": {"type": "boolean"},
                "validates_iss_aud": {"type": "boolean"},
            },
            "required": ["grant_type"],
        },
    },
    {
        "name": "audit_mfa_passkeys",
        "description": "Audit passkeys/WebAuthn support, MFA recovery codes, and brute-force throttling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "supports_webauthn": {"type": "boolean"},
                "recovery_codes_hashed": {"type": "boolean"},
                "recovery_codes_single_use": {"type": "boolean"},
                "step_up_for_sensitive_ops": {"type": "boolean"},
                "rate_limited_verification": {"type": "boolean"},
                "sms_only_mfa": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_session_csrf",
        "description": "Audit session cookie flags, CSRF defense, TTLs, rotation, and revocation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "http_only": {"type": "boolean"},
                "secure_cookie": {"type": "boolean"},
                "same_site": {"type": "string"},
                "csrf_protection": {"type": "boolean"},
                "rotates_on_login": {"type": "boolean"},
                "rotates_on_privilege_change": {"type": "boolean"},
                "revocation_supported": {"type": "boolean"},
                "idle_timeout_min": {"type": "integer"},
                "absolute_timeout_hours": {"type": "integer"},
            },
            "required": [],
        },
    },
    {
        "name": "build_auth_checklist",
        "description": "Generate a tailored authentication & session review checklist by profile.",
        "input_schema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "render_auth_review",
        "description": "Render a Markdown authentication & session architecture review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "app_name": {"type": "string"},
                "oidc": {"type": "object"},
                "mfa": {"type": "object"},
                "session": {"type": "object"},
            },
            "required": ["app_name"],
        },
    },
]


def _audit_oidc_pkce(args: dict[str, Any]) -> dict[str, Any]:
    grant = str(args.get("grant_type", "")).strip().lower()
    if not grant:
        raise ValueError("grant_type is required")
    pkce = str(args.get("pkce_method", "")).strip().upper()
    val_state = bool(args.get("validates_state", False))
    val_nonce = bool(args.get("validates_nonce", False))
    exact_redir = bool(args.get("exact_redirect_uri", False))
    val_iss_aud = bool(args.get("validates_iss_aud", True))

    blockers: list[str] = []
    warnings: list[str] = []

    if grant in _DEPRECATED_GRANTS:
        blockers.append(f"Grant type '{grant}' is deprecated and unsafe; migrate to authorization_code + PKCE.")
    if grant == "authorization_code" and pkce != "S256":
        blockers.append(f"PKCE method must be 'S256' (found '{pkce or 'none'}').")
    if grant == "authorization_code" and not val_state:
        blockers.append("Missing OAuth state validation (login CSRF risk).")
    if grant == "authorization_code" and not val_nonce:
        warnings.append("Validate OIDC nonce claim to bind ID token to client session.")
    if not exact_redir:
        blockers.append("redirect_uri matching must be exact (no wildcards or open prefix match).")
    if not val_iss_aud:
        blockers.append("Validate issuer (iss) and audience (aud) on every ID/access token.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "grant_type": grant,
        "pkce_method": pkce or "NONE",
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_mfa_passkeys(args: dict[str, Any]) -> dict[str, Any]:
    webauthn = bool(args.get("supports_webauthn", False))
    hashed = bool(args.get("recovery_codes_hashed", False))
    single_use = bool(args.get("recovery_codes_single_use", False))
    step_up = bool(args.get("step_up_for_sensitive_ops", False))
    rate_lim = bool(args.get("rate_limited_verification", False))
    sms_only = bool(args.get("sms_only_mfa", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not hashed:
        blockers.append("MFA recovery codes must be stored hashed (never plaintext).")
    if not single_use:
        blockers.append("MFA recovery codes must be invalidated after a single use.")
    if not rate_lim:
        blockers.append("MFA/OTP verification endpoints must enforce strict rate limiting/lockout.")
    if not webauthn:
        warnings.append("Offer WebAuthn/passkeys for phishing-resistant authentication.")
    if sms_only:
        warnings.append("Avoid SMS-only MFA due to SIM-swap risk; add TOTP or WebAuthn.")
    if not step_up:
        warnings.append("Require step-up re-authentication for sensitive actions (email/key/payout changes).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "supports_webauthn": webauthn,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_session_csrf(args: dict[str, Any]) -> dict[str, Any]:
    http_only = bool(args.get("http_only", False))
    secure = bool(args.get("secure_cookie", False))
    same_site = str(args.get("same_site", "")).strip().lower()
    csrf = bool(args.get("csrf_protection", False))
    rot_login = bool(args.get("rotates_on_login", False))
    rot_priv = bool(args.get("rotates_on_privilege_change", True))
    revocation = bool(args.get("revocation_supported", False))
    idle_min = int(args.get("idle_timeout_min", 0))
    abs_hrs = int(args.get("absolute_timeout_hours", 0))

    blockers: list[str] = []
    warnings: list[str] = []

    if not http_only:
        blockers.append("Session cookies must set HttpOnly to block script reads.")
    if not secure:
        blockers.append("Session cookies must set Secure (TLS-only transport).")
    if not csrf:
        blockers.append("Enable explicit CSRF defenses on state-changing cookie-authenticated endpoints.")
    if same_site not in _VALID_SAMESITE:
        warnings.append(f"Prefer SameSite=Lax or Strict (found '{same_site or 'unset'}').")
    if not rot_login or not rot_priv:
        blockers.append("Rotate session identifiers on login and on every privilege change (fixation defense).")
    if not revocation:
        blockers.append("Support immediate server-side session revocation on logout or password reset.")
    if idle_min <= 0 or idle_min > 120:
        warnings.append(f"Set bounded idle_timeout_min (15-60m recommended; found {idle_min}m).")
    if abs_hrs <= 0 or abs_hrs > 72:
        warnings.append(f"Set bounded absolute_timeout_hours (<= 24h recommended; found {abs_hrs}h).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "same_site": same_site or "unset",
        "idle_timeout_min": idle_min,
        "absolute_timeout_hours": abs_hrs,
        "blockers": blockers,
        "warnings": warnings,
    }


def _build_auth_checklist(args: dict[str, Any]) -> dict[str, Any]:
    profile = str(args.get("profile", "web_spa")).strip().lower()
    items = [
        {"id": "A1", "item": "Authorization Code + PKCE (S256) with exact redirect_uri matching."},
        {"id": "A2", "item": "Hashed single-use MFA recovery codes and rate-limited verification."},
        {"id": "A3", "item": "Session rotation on login/elevation and immediate revocation on logout."},
    ]
    if profile in {"web_spa", "web"}:
        items.append({"id": "A4", "item": "HttpOnly + Secure + SameSite cookies with explicit CSRF protection."})
    elif profile == "mobile":
        items.append({"id": "A4", "item": "Store refresh credentials in OS hardware-backed keystore/keychain."})
    elif profile == "b2b_enterprise":
        items.append({"id": "A4", "item": "Support SAML/OIDC SSO, SCIM deprovisioning, and tenant-scoped sessions."})
    items.append({"id": "A5", "item": "Offer WebAuthn/passkeys and step-up re-auth for high-risk mutations."})
    return {"profile": profile, "total_items": len(items), "items": items}


def _render_auth_review(args: dict[str, Any]) -> dict[str, Any]:
    app_name = str(args.get("app_name", "")).strip()
    if not app_name:
        raise ValueError("app_name is required")

    sections: list[str] = [f"# Auth & Session Architecture Review: {app_name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("oidc"), dict):
        r = _audit_oidc_pkce(args["oidc"])
        statuses.append(r["status"])
        sections.extend(["## 1. OIDC & PKCE", f"- Status: **{r['status']}** (grant `{r['grant_type']}`, PKCE `{r['pkce_method']}`)", ""])
    if isinstance(args.get("mfa"), dict):
        r = _audit_mfa_passkeys(args["mfa"])
        statuses.append(r["status"])
        sections.extend(["## 2. MFA & Passkeys", f"- Status: **{r['status']}** (WebAuthn `{r['supports_webauthn']}`)", ""])
    if isinstance(args.get("session"), dict):
        r = _audit_session_csrf(args["session"])
        statuses.append(r["status"])
        sections.extend(["## 3. Session & CSRF", f"- Status: **{r['status']}** (SameSite `{r['same_site']}`, idle `{r['idle_timeout_min']}m`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "app_name": app_name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_oidc_pkce": _audit_oidc_pkce,
    "audit_mfa_passkeys": _audit_mfa_passkeys,
    "audit_session_csrf": _audit_session_csrf,
    "build_auth_checklist": _build_auth_checklist,
    "render_auth_review": _render_auth_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="auth-design-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
