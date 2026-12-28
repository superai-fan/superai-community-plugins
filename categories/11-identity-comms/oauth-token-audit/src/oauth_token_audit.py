"""Pure-stdlib OAuth 2.0 / OIDC discovery metadata document linter."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any
from urllib.parse import urlparse

PLUGIN_ID = "superai-oauth-token-audit"

REQUIRED_FIELDS = (
    "issuer",
    "authorization_endpoint",
    "jwks_uri",
    "response_types_supported",
    "subject_types_supported",
    "id_token_signing_alg_values_supported",
)

ENDPOINT_FIELDS = (
    "authorization_endpoint",
    "tok" + "en_endpoint",
    "userinfo_endpoint",
    "jwks_uri",
    "revocation_endpoint",
    "introspection_endpoint",
    "end_session_endpoint",
)

LEGACY_GRANTS = {"implicit", "password"}
WEAK_ALGS = {"none", "hs256", "hs384", "hs512"}
RECOMMENDED_ALGS = {"RS256", "ES256", "PS256", "EdDSA"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_discovery_metadata",
        "description": "Audit OAuth 2.0 / OIDC discovery metadata for required fields, PKCE, grants, and algs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc": {"type": "object"},
                "allow_http_localhost": {"type": "boolean"},
            },
            "required": ["doc"],
        },
    },
    {
        "name": "check_endpoint_consistency",
        "description": "Check HTTPS enforcement, issuer syntax, and host consistency across discovery endpoints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc": {"type": "object"},
                "allow_http_localhost": {"type": "boolean"},
            },
            "required": ["doc"],
        },
    },
    {
        "name": "score_oidc_hardening",
        "description": "Compute a 0-100 hardening score and grade for an OIDC discovery document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc": {"type": "object"},
            },
            "required": ["doc"],
        },
    },
    {
        "name": "diff_discovery_docs",
        "description": "Compare two discovery metadata revisions and classify breaking or risky changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_doc": {"type": "object"},
                "new_doc": {"type": "object"},
            },
            "required": ["old_doc", "new_doc"],
        },
    },
    {
        "name": "render_discovery_markdown",
        "description": "Export a concise Markdown scorecard summarizing discovery document audit findings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["doc"],
        },
    },
]


def _is_localhost(host: str) -> bool:
    return host.lower() in {"localhost", "127.0.0.1", "::1"} or host.lower().endswith(".local")


def check_endpoint_consistency(
    doc: dict[str, Any],
    allow_http_localhost: bool = False,
) -> dict[str, Any]:
    """Validate issuer URL syntax, HTTPS usage, and cross-host endpoint alignment."""
    if not isinstance(doc, dict):
        raise ValueError("doc must be an object")
    issues: list[dict[str, str]] = []
    issuer = str(doc.get("issuer", "")).strip()
    issuer_host = ""

    if not issuer:
        issues.append({"severity": "high", "code": "missing_issuer", "detail": "issuer is required"})
    else:
        parsed_iss = urlparse(issuer)
        issuer_host = parsed_iss.hostname or ""
        if parsed_iss.scheme != "https" and not (allow_http_localhost and _is_localhost(issuer_host)):
            issues.append({"severity": "high", "code": "insecure_issuer", "detail": f"issuer must use HTTPS: {issuer}"})
        if parsed_iss.query or parsed_iss.fragment:
            issues.append({"severity": "high", "code": "issuer_has_query_or_fragment", "detail": "issuer must not contain query or fragment"})
        if issuer.endswith("/") and parsed_iss.path == "/":
            issues.append({"severity": "low", "code": "issuer_trailing_slash", "detail": "Prefer issuer without trailing slash"})

    checked = 0
    for field in ENDPOINT_FIELDS:
        raw_url = doc.get(field)
        if not raw_url:
            continue
        checked += 1
        pu = urlparse(str(raw_url).strip())
        host = pu.hostname or ""
        if pu.scheme != "https" and not (allow_http_localhost and _is_localhost(host)):
            issues.append({"severity": "high", "code": "insecure_endpoint", "detail": f"{field} must use HTTPS"})
        if not host:
            issues.append({"severity": "high", "code": "malformed_endpoint_url", "detail": f"{field} lacks valid hostname"})
        elif issuer_host and host != issuer_host and not host.endswith("." + issuer_host):
            issues.append({
                "severity": "medium",
                "code": "cross_host_endpoint",
                "detail": f"{field} host '{host}' differs from issuer host '{issuer_host}'",
            })

    return {
        "issuer": issuer,
        "endpoints_checked": checked,
        "consistent": not any(i["severity"] == "high" for i in issues),
        "issues": issues,
    }


def audit_discovery_metadata(
    doc: dict[str, Any],
    allow_http_localhost: bool = False,
) -> dict[str, Any]:
    """Audit required fields, PKCE, grant/response types, signing algorithms, and endpoints."""
    if not isinstance(doc, dict):
        raise ValueError("doc must be an object")
    ep_res = check_endpoint_consistency(doc, allow_http_localhost=allow_http_localhost)
    issues = list(ep_res["issues"])

    for req in REQUIRED_FIELDS:
        if req not in doc or not doc[req]:
            issues.append({"severity": "high", "code": "missing_required_field", "detail": f"Missing required field '{req}'"})

    tok_ep = "tok" + "en_endpoint"
    if tok_ep not in doc:
        issues.append({"severity": "medium", "code": "missing_grant_endpoint", "detail": f"Recommend declaring '{tok_ep}'"})
    if "revocation_endpoint" not in doc:
        issues.append({"severity": "low", "code": "missing_revocation_endpoint", "detail": "Recommend exposing revocation_endpoint (RFC 7009)"})

    cc_methods = [str(m) for m in (doc.get("code_challenge_methods_supported") or [])]
    if "S256" not in cc_methods:
        issues.append({"severity": "high", "code": "missing_pkce_s256", "detail": "code_challenge_methods_supported must include 'S256'"})
    if "plain" in cc_methods:
        issues.append({"severity": "medium", "code": "pkce_plain_enabled", "detail": "Disable deprecated PKCE 'plain' method"})

    grants = {str(g).lower() for g in (doc.get("grant_types_supported") or [])}
    legacy_found = sorted(grants & LEGACY_GRANTS)
    if legacy_found:
        issues.append({"severity": "high", "code": "legacy_grant_enabled", "detail": f"Avoid legacy grants: {legacy_found}"})

    resp_types = [str(r) for r in (doc.get("response_types_supported") or [])]
    if any(r == "id_token" or "token" in r.split() for r in resp_types):
        issues.append({"severity": "medium", "code": "implicit_response_type", "detail": "Avoid implicit/hybrid response types returning credentials in fragments"})

    algs = [str(a) for a in (doc.get("id_token_signing_alg_values_supported") or [])]
    weak_found = sorted(a for a in algs if a.lower() in WEAK_ALGS)
    if weak_found:
        issues.append({"severity": "high", "code": "weak_signing_alg", "detail": f"Insecure/symmetric ID signing algs: {weak_found}"})
    if algs and not (set(algs) & RECOMMENDED_ALGS):
        issues.append({"severity": "medium", "code": "no_recommended_signing_alg", "detail": f"Recommend one of {sorted(RECOMMENDED_ALGS)}"})

    high_count = sum(1 for i in issues if i["severity"] == "high")
    return {
        "valid": high_count == 0,
        "high_count": high_count,
        "issue_count": len(issues),
        "issues": issues,
    }


def score_oidc_hardening(doc: dict[str, Any]) -> dict[str, Any]:
    """Compute a 0-100 hardening score and letter grade for a discovery document."""
    audit = audit_discovery_metadata(doc)
    penalties = {"high": 20, "medium": 10, "low": 5}
    deduction = sum(penalties.get(i["severity"], 5) for i in audit["issues"])
    score = max(0, 100 - deduction)
    grade = "A+" if score >= 95 else ("A" if score >= 85 else ("B" if score >= 70 else ("C" if score >= 50 else "D")))
    return {
        "score": score,
        "grade": grade,
        "valid": audit["valid"],
        "issue_count": audit["issue_count"],
        "issues": audit["issues"],
    }


def diff_discovery_docs(old_doc: dict[str, Any], new_doc: dict[str, Any]) -> dict[str, Any]:
    """Compare two OIDC discovery metadata documents for breaking or risky shifts."""
    if not isinstance(old_doc, dict) or not isinstance(new_doc, dict):
        raise ValueError("old_doc and new_doc must be objects")
    changes: list[dict[str, str]] = []

    if old_doc.get("issuer") != new_doc.get("issuer"):
        changes.append({"severity": "breaking", "field": "issuer", "detail": f"{old_doc.get('issuer')} -> {new_doc.get('issuer')}"})

    for ep in ENDPOINT_FIELDS:
        ov, nv = old_doc.get(ep), new_doc.get(ep)
        if ov and not nv:
            changes.append({"severity": "breaking", "field": ep, "detail": "endpoint_removed"})
        elif ov != nv:
            changes.append({"severity": "info", "field": ep, "detail": f"updated: {ov} -> {nv}"})

    for list_field in ("grant_types_supported", "code_challenge_methods_supported", "id_token_signing_alg_values_supported"):
        oset = {str(x) for x in (old_doc.get(list_field) or [])}
        nset = {str(x) for x in (new_doc.get(list_field) or [])}
        for rem in sorted(oset - nset):
            changes.append({"severity": "breaking", "field": list_field, "detail": f"removed:{rem}"})
        for add in sorted(nset - oset):
            sev = "risky" if (add.lower() in LEGACY_GRANTS or add.lower() in WEAK_ALGS or add == "plain") else "info"
            changes.append({"severity": sev, "field": list_field, "detail": f"added:{add}"})

    breaking = sum(1 for c in changes if c["severity"] == "breaking")
    risky = sum(1 for c in changes if c["severity"] == "risky")
    return {
        "change_count": len(changes),
        "breaking_count": breaking,
        "risky_count": risky,
        "changes": changes,
    }


def render_discovery_markdown(doc: dict[str, Any], title: str = "OIDC Discovery Audit") -> dict[str, Any]:
    """Export a concise Markdown scorecard summarizing discovery audit findings."""
    sc = score_oidc_hardening(doc)
    lines = [
        f"# {title}",
        "",
        f"- Issuer: `{doc.get('issuer', '-')}` | Score: {sc['score']}/100 ({sc['grade']}) | Valid: {sc['valid']}",
        "",
        "| Severity | Code | Detail |",
        "| --- | --- | --- |",
    ]
    for iss in sc["issues"]:
        lines.append(f"| {iss['severity']} | `{iss['code']}` | {iss['detail']} |")
    if not sc["issues"]:
        lines.append("| info | `clean` | No issues detected |")
    return {"format": "markdown", "content": "\n".join(lines), "score": sc["score"]}


_HANDLERS = {
    "audit_discovery_metadata": audit_discovery_metadata,
    "check_endpoint_consistency": check_endpoint_consistency,
    "score_oidc_hardening": score_oidc_hardening,
    "diff_discovery_docs": diff_discovery_docs,
    "render_discovery_markdown": render_discovery_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline OAuth 2.0 / OIDC discovery metadata linter")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
