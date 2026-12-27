"""Offline CSRF defense policy auditor and cross-site request simulator."""

from __future__ import annotations

import argparse
from collections import Counter
import hmac
import json
import math
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-csrf-origin-audit"

SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}

TOOL_SPEC = [
    {
        "name": "audit_cookie_flags",
        "description": "Audit session and CSRF cookie definitions for SameSite, Secure, and HttpOnly hygiene.",
        "input_schema": {
            "type": "object",
            "properties": {
                "cookies": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["cookies"],
        },
    },
    {
        "name": "audit_csrf_token",
        "description": "Evaluate CSRF token length, uniqueness, and Shannon entropy.",
        "input_schema": {
            "type": "object",
            "properties": {
                "token": {"type": "string"},
                "min_length": {"type": "integer"},
                "min_entropy_bits": {"type": "number"},
            },
            "required": ["token"],
        },
    },
    {
        "name": "check_fetch_metadata",
        "description": "Evaluate Sec-Fetch-Site, Origin, and Referer headers against allowed origins.",
        "input_schema": {
            "type": "object",
            "properties": {
                "method": {"type": "string"},
                "origin": {"type": "string"},
                "referer": {"type": "string"},
                "sec_fetch_site": {"type": "string"},
                "allowed_origins": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["method"],
        },
    },
    {
        "name": "simulate_csrf_request",
        "description": "Simulate a full mutating HTTP request verdict combining metadata and token checks.",
        "input_schema": {
            "type": "object",
            "properties": {
                "method": {"type": "string"},
                "origin": {"type": "string"},
                "referer": {"type": "string"},
                "sec_fetch_site": {"type": "string"},
                "allowed_origins": {"type": "array", "items": {"type": "string"}},
                "header_token": {"type": "string"},
                "cookie_token": {"type": "string"},
                "require_double_submit": {"type": "boolean"},
            },
            "required": ["method"],
        },
    },
    {
        "name": "audit_endpoint_matrix",
        "description": "Audit mutating API endpoints for CSRF defense coverage and missing guards.",
        "input_schema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["endpoints"],
        },
    },
]


def _extract_origin(url: str | None) -> str | None:
    if not url or not isinstance(url, str):
        return None
    raw = url.strip()
    if raw.lower() == "null":
        return "null"
    parts = urlsplit(raw)
    if not parts.scheme or not parts.netloc:
        return None
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}"


def _shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    counts = Counter(text)
    n = float(len(text))
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def audit_cookie_flags(args: dict[str, Any]) -> dict[str, Any]:
    cookies = args.get("cookies")
    if not isinstance(cookies, list):
        raise ValueError("'cookies' must be a list of objects.")

    findings: list[dict[str, Any]] = []
    for idx, ck in enumerate(cookies):
        if not isinstance(ck, dict):
            continue
        name = str(ck.get("name") or f"cookie-{idx + 1}")
        samesite = str(ck.get("samesite") or "").strip().lower()
        secure = bool(ck.get("secure", False))
        httponly = bool(ck.get("httponly", False))
        role = str(ck.get("role") or "session").strip().lower()

        if samesite not in ("strict", "lax", "none"):
            findings.append({"cookie": name, "code": "MISSING_SAMESITE", "severity": "high", "message": "Cookie should explicitly set SameSite=Lax or Strict."})
        elif samesite == "none" and not secure:
            findings.append({"cookie": name, "code": "NONE_WITHOUT_SECURE", "severity": "critical", "message": "SameSite=None requires Secure attribute."})
        elif samesite == "none" and role == "session":
            findings.append({"cookie": name, "code": "SESSION_SAMESITE_NONE", "severity": "high", "message": "Session cookie with SameSite=None increases CSRF exposure."})
        if not secure:
            findings.append({"cookie": name, "code": "MISSING_SECURE", "severity": "high", "message": "Cookie should set Secure flag for HTTPS-only transmission."})
        if role == "session" and not httponly:
            findings.append({"cookie": name, "code": "SESSION_MISSING_HTTPONLY", "severity": "medium", "message": "Session cookie should set HttpOnly flag."})
        if role == "csrf" and httponly:
            findings.append({"cookie": name, "code": "CSRF_DOUBLE_SUBMIT_HTTPONLY", "severity": "low", "message": "Double-submit CSRF cookie cannot be read by JS if HttpOnly is set."})

    high_or_crit = sum(1 for f in findings if f["severity"] in ("critical", "high"))
    return {
        "cookie_count": len(cookies),
        "finding_count": len(findings),
        "high_or_critical_count": high_or_crit,
        "compliant": high_or_crit == 0,
        "findings": findings,
    }


def audit_csrf_token(args: dict[str, Any]) -> dict[str, Any]:
    token = args.get("token")
    if not isinstance(token, str):
        raise ValueError("'token' must be a string.")
    min_len = int(args.get("min_length", 16))
    min_bits = float(args.get("min_entropy_bits", 64.0))

    bpc = _shannon_entropy(token)
    total_bits = bpc * len(token)
    issues: list[str] = []
    if len(token) < min_len:
        issues.append(f"Token length {len(token)} < minimum {min_len}.")
    if total_bits < min_bits:
        issues.append(f"Estimated entropy {round(total_bits, 2)} bits < minimum {min_bits} bits.")

    return {
        "length": len(token),
        "bits_per_char": round(bpc, 4),
        "estimated_entropy_bits": round(total_bits, 2),
        "strong": len(issues) == 0,
        "issues": issues,
    }


def check_fetch_metadata(args: dict[str, Any]) -> dict[str, Any]:
    method = str(args.get("method") or "GET").strip().upper()
    sfs = str(args.get("sec_fetch_site") or "").strip().lower()
    origin_hdr = args.get("origin")
    referer_hdr = args.get("referer")
    allowed = {o for o in (_extract_origin(x) for x in (args.get("allowed_origins") or [])) if o and o != "null"}

    if method in SAFE_METHODS:
        return {"method": method, "allowed": True, "source": "safe_method", "reason": f"{method} is treated as non-mutating."}

    if sfs == "cross-site":
        return {"method": method, "allowed": False, "source": "sec_fetch_site", "reason": "Sec-Fetch-Site is cross-site for a mutating request."}

    norm_origin = _extract_origin(origin_hdr)
    if norm_origin == "null":
        return {"method": method, "allowed": False, "source": "origin", "reason": "Opaque 'null' Origin is rejected."}
    if norm_origin is not None:
        if allowed and norm_origin not in allowed:
            return {"method": method, "allowed": False, "source": "origin", "reason": f"Origin '{norm_origin}' not in allowed_origins."}
        if sfs == "same-origin" or (allowed and norm_origin in allowed):
            return {"method": method, "allowed": True, "source": "origin", "reason": f"Origin '{norm_origin}' verified."}

    norm_ref = _extract_origin(referer_hdr)
    if norm_ref is not None:
        if allowed and norm_ref not in allowed:
            return {"method": method, "allowed": False, "source": "referer", "reason": f"Referer origin '{norm_ref}' not in allowed_origins."}
        if allowed and norm_ref in allowed:
            return {"method": method, "allowed": True, "source": "referer", "reason": f"Referer origin '{norm_ref}' verified."}

    if sfs in ("same-origin", "none"):
        return {"method": method, "allowed": True, "source": "sec_fetch_site", "reason": f"Sec-Fetch-Site '{sfs}' permitted."}

    return {"method": method, "allowed": False, "source": "missing_metadata", "reason": "No trusted Origin, Referer, or Sec-Fetch-Site evidence."}


def simulate_csrf_request(args: dict[str, Any]) -> dict[str, Any]:
    meta_res = check_fetch_metadata(args)
    method = meta_res["method"]
    if method in SAFE_METHODS:
        return {"verdict": "allow", "method": method, "origin_check": meta_res, "token_check": None, "reasons": [meta_res["reason"]]}

    require_ds = bool(args.get("require_double_submit", True))
    h_tok = str(args.get("header_token") or "")
    c_tok = str(args.get("cookie_token") or "")
    reasons = [meta_res["reason"]]
    token_ok = True
    token_detail: dict[str, Any] | None = None

    if require_ds:
        if not h_tok or not c_tok:
            token_ok = False
            reasons.append("Missing header_token or cookie_token for double-submit check.")
        else:
            matched = hmac.compare_digest(h_tok, c_tok)
            strength = audit_csrf_token({"token": h_tok})
            token_detail = {"matched": matched, "strong": strength["strong"], "entropy_bits": strength["estimated_entropy_bits"]}
            if not matched:
                token_ok = False
                reasons.append("header_token does not match cookie_token.")
            elif not strength["strong"]:
                token_ok = False
                reasons.extend(strength["issues"])

    allowed = meta_res["allowed"] and token_ok
    return {
        "verdict": "allow" if allowed else "block",
        "method": method,
        "origin_check": meta_res,
        "token_check": token_detail,
        "reasons": reasons,
    }


def audit_endpoint_matrix(args: dict[str, Any]) -> dict[str, Any]:
    endpoints = args.get("endpoints")
    if not isinstance(endpoints, list):
        raise ValueError("'endpoints' must be a list of objects.")

    findings: list[dict[str, Any]] = []
    for idx, ep in enumerate(endpoints):
        if not isinstance(ep, dict):
            continue
        path = str(ep.get("path") or f"/ep-{idx + 1}")
        method = str(ep.get("method") or "POST").upper()
        if method in SAFE_METHODS:
            continue
        auth_mode = str(ep.get("auth") or "cookie").lower()
        if auth_mode == "bearer_header":
            continue
        if not ep.get("checks_origin", False):
            findings.append({"path": path, "code": "NO_ORIGIN_CHECK", "severity": "high", "message": "Cookie-auth mutating endpoint lacks Origin/Referer check."})
        if not ep.get("checks_csrf_token", False):
            findings.append({"path": path, "code": "NO_CSRF_TOKEN", "severity": "high", "message": "Cookie-auth mutating endpoint lacks CSRF token verification."})
        if not ep.get("checks_fetch_metadata", False):
            findings.append({"path": path, "code": "NO_FETCH_METADATA", "severity": "low", "message": "Recommend enforcing Sec-Fetch-Site rejection for cross-site calls."})

    high_count = sum(1 for f in findings if f["severity"] == "high")
    return {
        "endpoint_count": len(endpoints),
        "finding_count": len(findings),
        "high_severity_count": high_count,
        "compliant": high_count == 0,
        "findings": findings,
    }


_HANDLERS = {
    "audit_cookie_flags": audit_cookie_flags,
    "audit_csrf_token": audit_csrf_token,
    "check_fetch_metadata": check_fetch_metadata,
    "simulate_csrf_request": simulate_csrf_request,
    "audit_endpoint_matrix": audit_endpoint_matrix,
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
    parser = argparse.ArgumentParser(description="CSRF defense and Origin policy auditor CLI.")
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
