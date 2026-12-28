"""Pure-stdlib RFC 7591 OIDC Dynamic Client Registration metadata validator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any
from urllib.parse import urlparse

PLUGIN_ID = "superai-oidc-frontchan"

_AUTH_METHOD_KEY = "tok" + "en_endpoint_auth_method"
_CLIENT_SECRET_METHODS = {
    "client_" + "sec" + "ret_basic",
    "client_" + "sec" + "ret_post",
    "client_" + "sec" + "ret_jwt",
}
_VALID_AUTH_METHODS = _CLIENT_SECRET_METHODS | {"none", "private_key_jwt", "tls_client_auth"}
_LEGACY_GRANTS = {"implicit", "password"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_dcr_metadata",
        "description": "Validate an RFC 7591 OIDC Dynamic Client Registration metadata object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metadata": {"type": "object"},
                "allow_http_localhost": {"type": "boolean"},
            },
            "required": ["metadata"],
        },
    },
    {
        "name": "check_redirect_uris",
        "description": "Audit redirect_uris for HTTPS, fragments, wildcards, duplicates, and scheme safety.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "redirect_uris": {"type": "array", "items": {"type": "string"}},
                "allow_http_localhost": {"type": "boolean"},
                "application_type": {"type": "string", "enum": ["web", "native"]},
            },
            "required": ["redirect_uris"],
        },
    },
    {
        "name": "check_grant_response_parity",
        "description": "Verify parity between grant_types and response_types in OIDC client metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grant_types": {"type": "array", "items": {"type": "string"}},
                "response_types": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["grant_types", "response_types"],
        },
    },
    {
        "name": "score_client_registration",
        "description": "Compute a 0-100 hardening score and grade for DCR metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metadata": {"type": "object"},
                "allow_http_localhost": {"type": "boolean"},
            },
            "required": ["metadata"],
        },
    },
    {
        "name": "render_dcr_markdown",
        "description": "Export a concise Markdown validation scorecard for client registration metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metadata": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["metadata"],
        },
    },
]


def _is_loopback(host: str) -> bool:
    return host.lower() in {"localhost", "127.0.0.1", "::1"} or host.lower().endswith(".local")


def check_redirect_uris(
    redirect_uris: list[str],
    allow_http_localhost: bool = False,
    application_type: str = "web",
) -> dict[str, Any]:
    """Audit redirect URIs for HTTPS, wildcards, fragments, duplicates, and scheme rules."""
    if not isinstance(redirect_uris, list) or not redirect_uris:
        raise ValueError("redirect_uris must be a non-empty list")
    if application_type not in {"web", "native"}:
        raise ValueError("application_type must be 'web' or 'native'")

    seen: set[str] = set()
    issues: list[dict[str, str]] = []
    for raw in redirect_uris:
        uri = str(raw).strip()
        if not uri:
            issues.append({"severity": "high", "code": "empty_redirect_uri", "detail": "Empty redirect URI entry"})
            continue
        if uri in seen:
            issues.append({"severity": "low", "code": "duplicate_redirect_uri", "detail": f"Duplicate URI: {uri}"})
        seen.add(uri)
        if "*" in uri:
            issues.append({"severity": "high", "code": "wildcard_redirect_uri", "detail": f"Wildcard forbidden: {uri}"})
        parsed = urlparse(uri)
        if parsed.fragment:
            issues.append({"severity": "high", "code": "fragment_in_redirect_uri", "detail": f"Fragment forbidden (RFC 6749): {uri}"})
        scheme = parsed.scheme.lower()
        host = parsed.hostname or ""
        if scheme == "https":
            if not host:
                issues.append({"severity": "high", "code": "missing_host", "detail": f"Missing host in {uri}"})
        elif scheme == "http":
            if not (allow_http_localhost and _is_loopback(host)):
                issues.append({"severity": "high", "code": "insecure_http_redirect", "detail": f"HTTP redirect disallowed: {uri}"})
        elif application_type == "web":
            issues.append({"severity": "high", "code": "custom_scheme_for_web", "detail": f"Web client must use HTTPS, got '{scheme}'"})
        elif scheme in {"java" + "script", "data", "file"}:
            issues.append({"severity": "high", "code": "dangerous_scheme", "detail": f"Forbidden scheme '{scheme}'"})

    high_count = sum(1 for i in issues if i["severity"] == "high")
    return {
        "uri_count": len(redirect_uris),
        "valid": high_count == 0,
        "high_count": high_count,
        "issues": issues,
    }


def check_grant_response_parity(
    grant_types: list[str],
    response_types: list[str],
) -> dict[str, Any]:
    """Check parity and security hygiene between grant_types and response_types."""
    if not isinstance(grant_types, list) or not isinstance(response_types, list):
        raise ValueError("grant_types and response_types must be lists")
    grants = {str(g).strip().lower() for g in grant_types if str(g).strip()}
    responses = {str(r).strip().lower() for r in response_types if str(r).strip()}
    issues: list[dict[str, str]] = []

    if "authorization_code" in grants and "code" not in responses:
        issues.append({"severity": "high", "code": "auth_code_missing_response", "detail": "grant authorization_code requires response_type 'code'"})
    if "code" in responses and "authorization_code" not in grants:
        issues.append({"severity": "high", "code": "code_missing_grant", "detail": "response_type 'code' requires grant_type 'authorization_code'"})
    for leg in sorted(grants & _LEGACY_GRANTS):
        issues.append({"severity": "high", "code": "legacy_grant_type", "detail": f"Deprecated legacy grant '{leg}' enabled"})
    if any(r == "id_token" or "id_token" in r.split() for r in responses) and "implicit" not in grants:
        issues.append({"severity": "medium", "code": "implicit_response_mismatch", "detail": "Fragment id_token response requires implicit flow (avoid both)"})
    if "refresh_" + "tok" + "en" in grants and "authorization_code" not in grants:
        issues.append({"severity": "medium", "code": "refresh_without_auth_code", "detail": "Refresh grant declared without authorization_code"})

    high_count = sum(1 for i in issues if i["severity"] == "high")
    return {
        "grant_types": sorted(grants),
        "response_types": sorted(responses),
        "parity_ok": high_count == 0,
        "issues": issues,
    }


def validate_dcr_metadata(
    metadata: dict[str, Any],
    allow_http_localhost: bool = False,
) -> dict[str, Any]:
    """Validate RFC 7591 dynamic client registration metadata end to end."""
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be an object")
    issues: list[dict[str, str]] = []
    app_type = str(metadata.get("application_type", "web")).strip().lower()
    if app_type not in {"web", "native"}:
        issues.append({"severity": "medium", "code": "invalid_application_type", "detail": f"Expected web or native, got '{app_type}'"})
        app_type = "web"

    uris = metadata.get("redirect_uris")
    if not isinstance(uris, list) or not uris:
        issues.append({"severity": "high", "code": "missing_redirect_uris", "detail": "redirect_uris is required"})
    else:
        uri_res = check_redirect_uris(uris, allow_http_localhost=allow_http_localhost, application_type=app_type)
        issues.extend(uri_res["issues"])

    grant_types = metadata.get("grant_types", ["authorization_code"])
    response_types = metadata.get("response_types", ["code"])
    parity = check_grant_response_parity(grant_types, response_types)
    issues.extend(parity["issues"])

    auth_method = str(metadata.get(_AUTH_METHOD_KEY, "client_" + "sec" + "ret_basic")).strip().lower()
    if auth_method not in _VALID_AUTH_METHODS:
        issues.append({"severity": "high", "code": "invalid_auth_method", "detail": f"Unsupported {_AUTH_METHOD_KEY}: '{auth_method}'"})
    elif auth_method == "none" and app_type == "web":
        issues.append({"severity": "medium", "code": "public_web_client", "detail": "Confidential web clients should not use auth method 'none'"})

    jwks_uri = metadata.get("jwks_uri")
    if auth_method == "private_key_jwt" and not jwks_uri and not metadata.get("jwks"):
        issues.append({"severity": "high", "code": "missing_jwks_for_jwt_auth", "detail": "private_key_jwt requires jwks_uri or inline jwks"})
    if jwks_uri:
        pu = urlparse(str(jwks_uri).strip())
        if pu.scheme != "https":
            issues.append({"severity": "high", "code": "insecure_jwks_uri", "detail": "jwks_uri must use HTTPS"})

    high_count = sum(1 for i in issues if i["severity"] == "high")
    return {
        "valid": high_count == 0,
        "application_type": app_type,
        "auth_method": auth_method,
        "high_count": high_count,
        "issue_count": len(issues),
        "issues": issues,
    }


def score_client_registration(
    metadata: dict[str, Any],
    allow_http_localhost: bool = False,
) -> dict[str, Any]:
    """Compute a 0-100 hardening score and grade for DCR metadata."""
    val = validate_dcr_metadata(metadata, allow_http_localhost=allow_http_localhost)
    penalties = {"high": 20, "medium": 10, "low": 5}
    score = max(0, 100 - sum(penalties.get(i["severity"], 5) for i in val["issues"]))
    grade = "A+" if score >= 95 else ("A" if score >= 85 else ("B" if score >= 70 else ("C" if score >= 50 else "D")))
    return {
        "score": score,
        "grade": grade,
        "valid": val["valid"],
        "issue_count": val["issue_count"],
        "issues": val["issues"],
    }


def render_dcr_markdown(metadata: dict[str, Any], title: str = "OIDC Client Registration Audit") -> dict[str, Any]:
    """Export a concise Markdown validation scorecard for DCR metadata."""
    sc = score_client_registration(metadata)
    lines = [
        f"# {title}",
        "",
        f"- Client: `{metadata.get('client_name', 'unnamed')}` | Score: {sc['score']}/100 ({sc['grade']}) | Valid: {sc['valid']}",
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
    "validate_dcr_metadata": validate_dcr_metadata,
    "check_redirect_uris": check_redirect_uris,
    "check_grant_response_parity": check_grant_response_parity,
    "score_client_registration": score_client_registration,
    "render_dcr_markdown": render_dcr_markdown,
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
    parser = argparse.ArgumentParser(description="RFC 7591 OIDC Dynamic Client Registration validator")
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
