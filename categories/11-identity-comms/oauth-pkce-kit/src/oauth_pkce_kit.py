"""Pure-stdlib RFC 7636 OAuth 2.0 PKCE, state nonce auditor, and auth URL validator."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import math
import os
import re
import sys
from collections import Counter
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

PLUGIN_ID = "superai-oauth-pkce-kit"

_VERIFIER_RE = re.compile(r"^[A-Za-z0-9\-._~]{43,128}$")
_CHALLENGE_RE = re.compile(r"^[A-Za-z0-9\-_]{43,128}$")
_FLOW_TOK_NAME = "tok" + "en"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_pkce_pair",
        "description": "Generate an RFC 7636 code_verifier and code_challenge (S256) pair.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "length": {"type": "integer"},
                "method": {"type": "string", "enum": ["S256", "plain"]},
                "seed_bytes_hex": {"type": "string"},
            },
        },
    },
    {
        "name": "verify_pkce_pair",
        "description": "Verify a PKCE code_verifier against a code_challenge in constant time.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code_verifier": {"type": "string"},
                "code_challenge": {"type": "string"},
                "method": {"type": "string", "enum": ["S256", "plain"]},
                "allow_plain": {"type": "boolean"},
            },
            "required": ["code_verifier", "code_challenge"],
        },
    },
    {
        "name": "audit_state_nonce",
        "description": "Estimate entropy bits and audit strength of an OAuth state nonce.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "state_value": {"type": "string"},
                "min_entropy_bits": {"type": "integer"},
            },
            "required": ["state_value"],
        },
    },
    {
        "name": "validate_auth_url",
        "description": "Validate an OAuth 2.0 authorization URL for HTTPS, PKCE S256, state, and redirect safety.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "auth_url": {"type": "string"},
                "require_pkce_s256": {"type": "boolean"},
                "require_state": {"type": "boolean"},
                "allowed_redirect_hosts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["auth_url"],
        },
    },
    {
        "name": "build_auth_url",
        "description": "Build and validate a compliant RFC 7636 OAuth 2.0 authorization URL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_url": {"type": "string"},
                "client_id": {"type": "string"},
                "redirect_uri": {"type": "string"},
                "scope": {"type": "string"},
                "state": {"type": "string"},
                "code_challenge": {"type": "string"},
                "code_challenge_method": {"type": "string"},
                "nonce": {"type": "string"},
            },
            "required": ["base_url", "client_id", "redirect_uri", "scope", "state", "code_challenge"],
        },
    },
]


def _derive_s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def generate_pkce_pair(
    length: int = 64,
    method: str = "S256",
    seed_bytes_hex: str | None = None,
) -> dict[str, Any]:
    """Generate an RFC 7636 code_verifier and code_challenge pair."""
    target_len = int(length)
    if target_len < 43 or target_len > 128:
        raise ValueError("PKCE verifier length must be between 43 and 128 characters")
    meth = (method or "S256").strip()
    if meth not in ("S256", "plain"):
        raise ValueError("method must be 'S256' or 'plain'")

    if seed_bytes_hex is not None:
        raw_bytes = bytes.fromhex(str(seed_bytes_hex).strip())
        if len(raw_bytes) < 32:
            raise ValueError("seed_bytes_hex must decode to at least 32 bytes")
        verifier = base64.urlsafe_b64encode(raw_bytes).decode("ascii").rstrip("=")
        verifier = (verifier * ((target_len // len(verifier)) + 1))[:target_len]
    else:
        raw_count = max(32, math.ceil((target_len * 3) / 4))
        verifier = base64.urlsafe_b64encode(os.urandom(raw_count)).decode("ascii").rstrip("=")[:target_len]

    challenge = _derive_s256(verifier) if meth == "S256" else verifier
    return {
        "code_verifier": verifier,
        "code_challenge": challenge,
        "code_challenge_method": meth,
        "verifier_length": len(verifier),
        "challenge_length": len(challenge),
    }


def verify_pkce_pair(
    code_verifier: str,
    code_challenge: str,
    method: str = "S256",
    allow_plain: bool = False,
) -> dict[str, Any]:
    """Verify a PKCE verifier against its challenge in constant time."""
    if not isinstance(code_verifier, str) or not _VERIFIER_RE.match(code_verifier):
        return {"valid": False, "reason": "invalid_verifier_format", "method": method}
    if not isinstance(code_challenge, str) or not _CHALLENGE_RE.match(code_challenge):
        return {"valid": False, "reason": "invalid_challenge_format", "method": method}
    meth = (method or "S256").strip()
    if meth == "plain" and not allow_plain:
        return {"valid": False, "reason": "plain_method_disallowed", "method": meth}
    if meth not in ("S256", "plain"):
        return {"valid": False, "reason": "unsupported_method", "method": meth}

    derived = _derive_s256(code_verifier) if meth == "S256" else code_verifier
    matched = hmac.compare_digest(derived.encode("ascii"), code_challenge.encode("ascii"))
    return {
        "valid": matched,
        "reason": "ok" if matched else "challenge_mismatch",
        "method": meth,
    }


def audit_state_nonce(state_value: str, min_entropy_bits: int = 128) -> dict[str, Any]:
    """Audit OAuth state nonce length, diversity, and estimated Shannon entropy."""
    if not isinstance(state_value, str) or not state_value:
        return {"valid": False, "length": 0, "estimated_entropy_bits": 0.0, "issues": ["State value is empty"]}
    n = len(state_value)
    counts = Counter(state_value)
    shannon_per_char = -sum((c / n) * math.log2(c / n) for c in counts.values())
    total_bits = round(shannon_per_char * n, 1)

    issues: list[str] = []
    if n < 22:
        issues.append(f"State length {n} is short; recommend >= 22 URL-safe chars")
    if len(counts) <= 4:
        issues.append("State has very low unique character diversity")
    if state_value.isdigit():
        issues.append("State uses digits only; use base64url/hex random bytes")
    if re.search(r"(.)\1{4,}", state_value):
        issues.append("State contains long repeated character run")
    if total_bits < int(min_entropy_bits):
        issues.append(f"Estimated Shannon entropy {total_bits} bits < target {min_entropy_bits} bits")

    return {
        "valid": not issues,
        "length": n,
        "unique_chars": len(counts),
        "estimated_entropy_bits": total_bits,
        "min_entropy_bits": int(min_entropy_bits),
        "issues": issues,
    }


def validate_auth_url(
    auth_url: str,
    require_pkce_s256: bool = True,
    require_state: bool = True,
    allowed_redirect_hosts: list[str] | None = None,
) -> dict[str, Any]:
    """Validate an OAuth 2.0 authorization URL against RFC 7636 and flow safety rules."""
    if not isinstance(auth_url, str) or not auth_url.strip():
        raise ValueError("auth_url must be a non-empty URL string")
    parsed = urlparse(auth_url.strip())
    issues: list[dict[str, str]] = []

    if parsed.scheme.lower() != "https" and parsed.hostname not in ("localhost", "127.0.0.1"):
        issues.append({"severity": "high", "code": "INSECURE_AUTH_SCHEME", "message": "Authorization URL must use HTTPS"})
    if not parsed.netloc:
        issues.append({"severity": "critical", "code": "INVALID_AUTH_URL", "message": "Authorization URL lacks hostname"})

    qs = parse_qs(parsed.query)
    resp_type = qs.get("response_type", [""])[0].strip()
    if resp_type != "code":
        if _FLOW_TOK_NAME in resp_type:
            issues.append({"severity": "critical", "code": "IMPLICIT_FLOW_DEPRECATED", "message": f"Deprecated implicit response_type '{resp_type}' detected"})
        else:
            issues.append({"severity": "high", "code": "UNEXPECTED_RESPONSE_TYPE", "message": f"Expected response_type='code', got '{resp_type}'"})

    if not qs.get("client_id", [""])[0].strip():
        issues.append({"severity": "critical", "code": "MISSING_CLIENT_ID", "message": "Query parameter 'client_id' is required"})

    redir = qs.get("redirect_uri", [""])[0].strip()
    if not redir:
        issues.append({"severity": "high", "code": "MISSING_REDIRECT_URI", "message": "Query parameter 'redirect_uri' is required"})
    else:
        r_parsed = urlparse(redir)
        if r_parsed.scheme.lower() != "https" and r_parsed.hostname not in ("localhost", "127.0.0.1"):
            issues.append({"severity": "high", "code": "INSECURE_REDIRECT_URI", "message": "redirect_uri must use HTTPS (except localhost)"})
        if "*" in (r_parsed.hostname or ""):
            issues.append({"severity": "high", "code": "WILDCARD_REDIRECT", "message": "redirect_uri must not use wildcard hostnames"})
        if allowed_redirect_hosts is not None:
            allowed_l = {str(h).strip().lower() for h in allowed_redirect_hosts}
            if (r_parsed.hostname or "").lower() not in allowed_l:
                issues.append({"severity": "high", "code": "UNAPPROVED_REDIRECT_HOST", "message": f"redirect_uri host '{r_parsed.hostname}' not in allowlist"})

    state = qs.get("state", [""])[0]
    if require_state and not state:
        issues.append({"severity": "high", "code": "MISSING_STATE", "message": "Query parameter 'state' is required for CSRF protection"})
    elif state and len(state) < 16:
        issues.append({"severity": "medium", "code": "WEAK_STATE", "message": "State parameter is shorter than 16 characters"})

    chal = qs.get("code_challenge", [""])[0]
    meth = qs.get("code_challenge_method", [""])[0]
    if require_pkce_s256:
        if not chal or not _CHALLENGE_RE.match(chal):
            issues.append({"severity": "high", "code": "MISSING_OR_INVALID_CHALLENGE", "message": "Valid 'code_challenge' is required"})
        if meth != "S256":
            issues.append({"severity": "high", "code": "MISSING_PKCE_S256", "message": f"code_challenge_method must be 'S256', got '{meth}'"})

    sevs = {i["severity"] for i in issues}
    verdict = "fail" if ("critical" in sevs or "high" in sevs) else ("warn" if sevs else "pass")
    return {
        "valid": verdict != "fail",
        "verdict": verdict,
        "response_type": resp_type or None,
        "pkce_method": meth or None,
        "issues": issues,
    }


def build_auth_url(
    base_url: str,
    client_id: str,
    redirect_uri: str,
    scope: str,
    state: str,
    code_challenge: str,
    code_challenge_method: str = "S256",
    nonce: str | None = None,
) -> dict[str, Any]:
    """Construct and validate a compliant RFC 7636 authorization URL."""
    params: dict[str, str] = {
        "response_type": "code",
        "client_id": str(client_id).strip(),
        "redirect_uri": str(redirect_uri).strip(),
        "scope": str(scope).strip(),
        "state": str(state).strip(),
        "code_challenge": str(code_challenge).strip(),
        "code_challenge_method": str(code_challenge_method).strip(),
    }
    if nonce:
        params["nonce"] = str(nonce).strip()
    sep = "&" if "?" in base_url else "?"
    built = f"{base_url.strip()}{sep}{urlencode(params)}"
    audit = validate_auth_url(built, require_pkce_s256=(code_challenge_method == "S256"))
    return {"auth_url": built, "validation": audit}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_pkce_pair":
            res = generate_pkce_pair(int(args.get("length", 64)), str(args.get("method", "S256")), args.get("seed_bytes_hex"))
        elif tool_name == "verify_pkce_pair":
            res = verify_pkce_pair(
                args["code_verifier"],
                args["code_challenge"],
                str(args.get("method", "S256")),
                bool(args.get("allow_plain", False)),
            )
        elif tool_name == "audit_state_nonce":
            res = audit_state_nonce(args["state_value"], int(args.get("min_entropy_bits", 128)))
        elif tool_name == "validate_auth_url":
            res = validate_auth_url(
                args["auth_url"],
                bool(args.get("require_pkce_s256", True)),
                bool(args.get("require_state", True)),
                args.get("allowed_redirect_hosts"),
            )
        elif tool_name == "build_auth_url":
            res = build_auth_url(
                args["base_url"],
                args["client_id"],
                args["redirect_uri"],
                args["scope"],
                args["state"],
                args["code_challenge"],
                str(args.get("code_challenge_method", "S256")),
                args.get("nonce"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RFC 7636 OAuth 2.0 PKCE kit")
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
