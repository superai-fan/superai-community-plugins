"""Pure-stdlib offline OAuth 2.0/OIDC scope and grant-flow least-privilege auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-oauth-scope-auditor"

_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}
_DEPRECATED_GRANTS = frozenset({"implicit", "password"})
_BROAD_TOKENS = ("admin", "superuser", "root", "manage", "all", "full")
_WRITE_TOKENS = ("write", "update", "create", "edit", "modify", "post", "put")
_DELETE_TOKENS = ("delete", "remove", "destroy", "drop", "purge", "revoke")
_EXPORT_TOKENS = ("export", "dump", "download", "backup")

_CONFLICT_RULES: tuple[dict[str, Any], ...] = (
    {
        "id": "SOD-WRITE-APPROVE",
        "severity": "high",
        "group_a": ("write", "create", "update", "submit"),
        "group_b": ("approve", "review", "signoff"),
        "message": "Same client holds both mutating/submit and approval scopes (SoD violation).",
    },
    {
        "id": "SOD-ADMIN-AUDIT",
        "severity": "high",
        "group_a": ("admin", "superuser", "manage"),
        "group_b": ("audit", "logs:delete", "audit:write"),
        "message": "Admin scope combined with audit-log access weakens tamper independence.",
    },
    {
        "id": "RISK-OFFLINE-HIGH-PRIV",
        "severity": "high",
        "group_a": ("offline_access",),
        "group_b": ("admin", "delete", "write", "*"),
        "message": "Long-lived offline_access paired with high-privilege/mutating scopes amplifies breach impact.",
    },
    {
        "id": "RISK-BILLING-USER-MGMT",
        "severity": "medium",
        "group_a": ("billing", "payments"),
        "group_b": ("users:write", "roles:write", "admin"),
        "message": "Billing/payments combined with identity/role mutation elevates fraud exposure.",
    },
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_client_config",
        "description": "Audit OAuth 2.0/OIDC client config for grant, PKCE, redirect URI, TTL, and scope risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config": {"type": "object"},
            },
            "required": ["config"],
        },
    },
    {
        "name": "audit_scope_grants",
        "description": "Classify and risk-score a list of granted OAuth scopes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scopes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["scopes"],
        },
    },
    {
        "name": "detect_scope_conflicts",
        "description": "Detect mutually risky or segregation-of-duties scope combinations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scopes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["scopes"],
        },
    },
    {
        "name": "recommend_minimal_scopes",
        "description": "Compare granted scopes to required scopes and recommend a least-privilege set.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "granted_scopes": {"type": "array", "items": {"type": "string"}},
                "required_scopes": {"type": "array", "items": {"type": "string"}},
                "scope_aliases": {"type": "object"},
            },
            "required": ["granted_scopes", "required_scopes"],
        },
    },
    {
        "name": "compare_scope_revisions",
        "description": "Diff two OAuth scope revisions and classify expansions versus reductions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "array", "items": {"type": "string"}},
                "after": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["before", "after"],
        },
    },
]


def _classify_scope(scope: str) -> dict[str, Any]:
    raw = str(scope).strip()
    low = raw.lower()
    if not raw:
        return {"scope": raw, "tier": "empty", "risk": 0, "wildcard": False}
    is_wildcard = "*" in raw
    if low in ("*", "*:*", "all", "full_access", "admin:*"):
        return {"scope": raw, "tier": "wildcard_admin", "risk": 40, "wildcard": True}
    if any(tok in low for tok in _BROAD_TOKENS):
        return {"scope": raw, "tier": "admin", "risk": 30 if is_wildcard else 22, "wildcard": is_wildcard}
    if any(tok in low for tok in _DELETE_TOKENS):
        return {"scope": raw, "tier": "destructive", "risk": 22 if is_wildcard else 16, "wildcard": is_wildcard}
    if low == "offline_access":
        return {"scope": raw, "tier": "offline", "risk": 12, "wildcard": False}
    if is_wildcard:
        return {"scope": raw, "tier": "wildcard", "risk": 24, "wildcard": True}
    if any(tok in low for tok in _WRITE_TOKENS):
        return {"scope": raw, "tier": "write", "risk": 10, "wildcard": False}
    if any(tok in low for tok in _EXPORT_TOKENS):
        return {"scope": raw, "tier": "export", "risk": 12, "wildcard": False}
    return {"scope": raw, "tier": "read", "risk": 2, "wildcard": False}


def _match_tokens(scopes: list[str], tokens: tuple[str, ...]) -> list[str]:
    hits: list[str] = []
    for s in scopes:
        low = s.lower()
        if any(tok == low or tok in low for tok in tokens):
            hits.append(s)
    return hits


def detect_scope_conflicts(scopes: list[str]) -> dict[str, Any]:
    """Identify mutually risky or segregation-of-duties scope combinations."""
    if not isinstance(scopes, list):
        raise ValueError("scopes must be a list of strings")
    norm = [str(s).strip() for s in scopes if str(s).strip()]
    conflicts: list[dict[str, Any]] = []
    for rule in _CONFLICT_RULES:
        hits_a = _match_tokens(norm, rule["group_a"])
        hits_b = _match_tokens(norm, rule["group_b"])
        if hits_a and hits_b:
            conflicts.append({
                "id": rule["id"],
                "severity": rule["severity"],
                "scopes_a": sorted(set(hits_a)),
                "scopes_b": sorted(set(hits_b)),
                "message": rule["message"],
            })
    return {
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "verdict": "warn" if conflicts else "pass",
    }


def audit_scope_grants(scopes: list[str]) -> dict[str, Any]:
    """Classify and risk-score a list of granted OAuth scopes."""
    if not isinstance(scopes, list):
        raise ValueError("scopes must be a list of strings")
    norm = list(dict.fromkeys(str(s).strip() for s in scopes if str(s).strip()))
    classified = [_classify_scope(s) for s in norm]
    tier_counts: dict[str, int] = {}
    findings: list[dict[str, str]] = []
    total_risk = 0
    for item in classified:
        tier = item["tier"]
        tier_counts[tier] = tier_counts.get(tier, 0) + 1
        total_risk += item["risk"]
        if tier == "wildcard_admin":
            findings.append({"rule_id": "SCOPE-WILDCARD-ADMIN", "severity": "critical", "scope": item["scope"], "message": f"Unrestricted wildcard/admin scope '{item['scope']}' granted."})
        elif item["wildcard"]:
            findings.append({"rule_id": "SCOPE-WILDCARD", "severity": "high", "scope": item["scope"], "message": f"Wildcard scope '{item['scope']}' grants excessive permissions."})
        elif tier == "admin":
            findings.append({"rule_id": "SCOPE-ADMIN", "severity": "high", "scope": item["scope"], "message": f"Admin-tier scope '{item['scope']}' requires explicit justification."})
        elif tier == "destructive":
            findings.append({"rule_id": "SCOPE-DESTRUCTIVE", "severity": "medium", "scope": item["scope"], "message": f"Destructive scope '{item['scope']}' can remove data permanently."})
        elif tier == "offline":
            findings.append({"rule_id": "SCOPE-OFFLINE", "severity": "low", "scope": item["scope"], "message": "offline_access issues long-lived refresh tokens."})

    conflict_report = detect_scope_conflicts(norm)
    for c in conflict_report["conflicts"]:
        findings.append({"rule_id": c["id"], "severity": c["severity"], "scope": ", ".join(c["scopes_a"] + c["scopes_b"]), "message": c["message"]})
        total_risk += 15 if c["severity"] == "high" else 8

    risk_score = min(100, total_risk)
    verdict = "block" if any(f["severity"] == "critical" for f in findings) or risk_score >= 55 else (
        "warn" if findings else "pass"
    )
    return {
        "scope_count": len(norm),
        "tier_counts": tier_counts,
        "classified": classified,
        "conflicts": conflict_report["conflicts"],
        "risk_score": risk_score,
        "verdict": verdict,
        "findings": findings,
    }


def _add(findings: list[dict[str, str]], rule_id: str, severity: str, message: str, remediation: str) -> None:
    findings.append({"rule_id": rule_id, "severity": severity, "message": message, "remediation": remediation})


def audit_client_config(config: dict[str, Any]) -> dict[str, Any]:
    """Audit an OAuth 2.0/OIDC client configuration for security hygiene."""
    if not isinstance(config, dict):
        raise ValueError("config must be a JSON object")
    findings: list[dict[str, str]] = []
    client_id = str(config.get("client_id", "unnamed-client"))
    client_type = str(config.get("client_type", "confidential")).strip().lower()
    grant_types = [str(g).strip().lower() for g in (config.get("grant_types") or [])]
    redirect_uris = [str(u).strip() for u in (config.get("redirect_uris") or [])]
    scopes = [str(s).strip() for s in (config.get("scopes") or []) if str(s).strip()]

    for grant in grant_types:
        if grant in _DEPRECATED_GRANTS:
            _add(
                findings, f"OAUTH-DEPRECATED-{grant.upper()}", "critical",
                f"Client '{client_id}' enables deprecated grant_type '{grant}'.",
                "Migrate to authorization_code with PKCE (S256).",
            )

    if "authorization_code" in grant_types:
        pkce_req = bool(config.get("pkce_required", False))
        pkce_method = str(config.get("pkce_method", "")).strip()
        if not pkce_req:
            sev = "critical" if client_type == "public" else "high"
            _add(findings, "OAUTH-PKCE-MISSING", sev, f"PKCE is not enforced for {client_type} client '{client_id}'.", "Set pkce_required=true with pkce_method='S256'.")
        elif pkce_method and pkce_method.upper() != "S256":
            _add(findings, "OAUTH-PKCE-WEAK-METHOD", "high", f"PKCE method '{pkce_method}' is weak/downgradeable.", "Require pkce_method='S256' and reject 'plain'.")

    for uri in redirect_uris:
        low_uri = uri.lower()
        if "*" in uri:
            _add(findings, "OAUTH-WILDCARD-REDIRECT", "critical", f"Wildcard redirect URI '{uri}' allows open-redirect theft.", "Register exact redirect URIs only.")
        elif low_uri.startswith("http://") and not (low_uri.startswith("http://localhost") or low_uri.startswith("http://127.0.0.1")):
            _add(findings, "OAUTH-INSECURE-REDIRECT", "high", f"Non-HTTPS redirect URI '{uri}' exposes auth codes.", "Use HTTPS for all non-loopback redirect URIs.")

    access_ttl = config.get("access_token_ttl_seconds")
    if isinstance(access_ttl, (int, float)) and access_ttl > 3600:
        _add(findings, "OAUTH-LONG-ACCESS-TTL", "medium", f"Access token TTL ({int(access_ttl)}s) exceeds 3600s guideline.", "Lower access token TTL to 300-3600 seconds.")

    refresh_ttl = config.get("refresh_token_ttl_seconds")
    if isinstance(refresh_ttl, (int, float)) and refresh_ttl > 2592000:
        _add(findings, "OAUTH-LONG-REFRESH-TTL", "low", f"Refresh token TTL ({int(refresh_ttl)}s) exceeds 30 days.", "Enable refresh token rotation and bound TTL <= 30 days.")

    if "refresh_token" in grant_types and config.get("refresh_token_rotation") is False:
        _add(findings, "OAUTH-NO-REFRESH-ROTATION", "medium", "Refresh token rotation is disabled.", "Enable refresh token rotation with reuse detection.")

    scope_audit = audit_scope_grants(scopes)
    for sf in scope_audit["findings"]:
        _add(findings, sf["rule_id"], sf["severity"], sf["message"], "Apply least-privilege scope selection.")

    penalty = min(100, sum(_SEV_WEIGHT.get(f["severity"], 5) for f in findings))
    verdict = "block" if any(f["severity"] == "critical" for f in findings) or penalty >= 45 else (
        "warn" if findings else "pass"
    )
    return {
        "client_id": client_id,
        "client_type": client_type,
        "risk_score": penalty,
        "security_score": max(0, 100 - penalty),
        "verdict": verdict,
        "findings": findings,
        "scope_audit": scope_audit,
    }


def recommend_minimal_scopes(
    granted_scopes: list[str],
    required_scopes: list[str],
    scope_aliases: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Identify excess granted scopes and recommend a least-privilege bundle."""
    if not isinstance(granted_scopes, list) or not isinstance(required_scopes, list):
        raise ValueError("granted_scopes and required_scopes must be lists")
    granted = list(dict.fromkeys(str(s).strip() for s in granted_scopes if str(s).strip()))
    required = list(dict.fromkeys(str(s).strip() for s in required_scopes if str(s).strip()))
    aliases = {str(k).strip(): [str(x).strip() for x in v] for k, v in (scope_aliases or {}).items() if isinstance(v, list)}

    covered: set[str] = set()
    needed: list[str] = []
    for req in required:
        if req in granted:
            needed.append(req)
            covered.add(req)
        else:
            for g in granted:
                if req in aliases.get(g, []) or (g.endswith(":*") and req.startswith(g[:-1])):
                    covered.add(req)

    excess = [g for g in granted if g not in required]
    missing = [r for r in required if r not in covered]
    recommended = list(dict.fromkeys(required))
    before_risk = audit_scope_grants(granted)["risk_score"]
    after_risk = audit_scope_grants(recommended)["risk_score"]
    return {
        "granted_count": len(granted),
        "recommended_scopes": recommended,
        "excess_scopes": excess,
        "missing_scopes": missing,
        "risk_before": before_risk,
        "risk_after": after_risk,
        "risk_reduction": max(0, before_risk - after_risk),
    }


def compare_scope_revisions(before: list[str], after: list[str]) -> dict[str, Any]:
    """Diff before and after OAuth scope lists and report privilege delta."""
    if not isinstance(before, list) or not isinstance(after, list):
        raise ValueError("before and after must be lists of strings")
    set_b = {str(s).strip() for s in before if str(s).strip()}
    set_a = {str(s).strip() for s in after if str(s).strip()}
    added = sorted(set_a - set_b)
    removed = sorted(set_b - set_a)
    audit_b = audit_scope_grants(sorted(set_b))
    audit_a = audit_scope_grants(sorted(set_a))
    delta = audit_a["risk_score"] - audit_b["risk_score"]
    return {
        "added": added,
        "removed": removed,
        "unchanged_count": len(set_a & set_b),
        "before_risk": audit_b["risk_score"],
        "after_risk": audit_a["risk_score"],
        "risk_delta": delta,
        "privilege_expanded": delta > 0 or any(_classify_scope(s)["risk"] >= 16 for s in added),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_client_config":
            result = audit_client_config(args["config"])
        elif tool_name == "audit_scope_grants":
            result = audit_scope_grants(args["scopes"])
        elif tool_name == "detect_scope_conflicts":
            result = detect_scope_conflicts(args["scopes"])
        elif tool_name == "recommend_minimal_scopes":
            result = recommend_minimal_scopes(
                args["granted_scopes"],
                args["required_scopes"],
                scope_aliases=args.get("scope_aliases"),
            )
        elif tool_name == "compare_scope_revisions":
            result = compare_scope_revisions(args["before"], args["after"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="OAuth scope and flow auditor")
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
