"""Pure-stdlib HTTP security header, CSP, and CORS policy analyzer and hardener."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-csp-cors-hardener"

_KNOWN_CSP_DIRECTIVES = {
    "default-src", "script-src", "script-src-elem", "script-src-attr",
    "style-src", "style-src-elem", "style-src-attr", "img-src", "font-src",
    "connect-src", "media-src", "object-src", "frame-src", "child-src",
    "worker-src", "manifest-src", "prefetch-src", "base-uri", "form-action",
    "frame-ancestors", "navigate-to", "report-uri", "report-to",
    "sandbox", "upgrade-insecure-requests", "block-all-mixed-content",
    "require-trusted-types-for", "trusted-types", "plugin-types",
}

_FALLBACK_CHAIN: dict[str, tuple[str, ...]] = {
    "script-src": ("script-src", "default-src"),
    "script-src-elem": ("script-src-elem", "script-src", "default-src"),
    "style-src": ("style-src", "default-src"),
    "img-src": ("img-src", "default-src"),
    "connect-src": ("connect-src", "default-src"),
    "font-src": ("font-src", "default-src"),
    "object-src": ("object-src", "default-src"),
    "frame-src": ("frame-src", "child-src", "default-src"),
    "base-uri": ("base-uri",),
    "frame-ancestors": ("frame-ancestors",),
    "form-action": ("form-action",),
}

_RISKY_CSP_TOKENS = {
    "'unsafe-inline'": ("high", 15, "Allows inline scripts/styles and weakens XSS protection."),
    "'unsafe-eval'": ("high", 20, "Permits dynamic code generation and increases XSS impact."),
    "data:": ("medium", 8, "Allows data: URI payloads which can bypass origin checks."),
    "blob:": ("low", 4, "Allows blob: URIs; restrict only to trusted directives."),
    "*": ("high", 18, "Wildcard source grants broad origin access."),
    "http:": ("medium", 10, "Permits unencrypted HTTP sources."),
}

_SENSITIVE_CORS_EXPOSE = {"authorization", "set-cookie", "x-api-key", "x-auth-token", "x-session-id"}
_RISKY_CORS_METHODS = {"PUT", "DELETE", "PATCH", "TRACE", "CONNECT"}
_NONCE_RE = re.compile(r"^'nonce-[A-Za-z0-9+/=_-]+'$")
_HASH_RE = re.compile(r"^'sha(?:256|384|512)-[A-Za-z0-9+/=_-]+'$")
_MAX_AGE_RE = re.compile(r"max-age\s*=\s*(\d+)", re.IGNORECASE)

_PRESETS: dict[str, dict[str, str]] = {
    "spa": {
        "Content-Security-Policy": (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; "
            "form-action 'self'; frame-ancestors 'none'; upgrade-insecure-requests"
        ),
        "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        "Cross-Origin-Opener-Policy": "same-origin",
        "Cross-Origin-Resource-Policy": "same-origin",
    },
    "api": {
        "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), interest-cohort=()",
        "Cross-Origin-Resource-Policy": "same-site",
        "Cache-Control": "no-store",
    },
    "static": {
        "Content-Security-Policy": (
            "default-src 'none'; style-src 'self'; img-src 'self'; font-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'; upgrade-insecure-requests"
        ),
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
        "Cross-Origin-Opener-Policy": "same-origin",
    },
    "docs": {
        "Content-Security-Policy": (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; "
            "frame-ancestors 'self'; upgrade-insecure-requests"
        ),
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "SAMEORIGIN",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        "Cross-Origin-Opener-Policy": "same-origin",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_csp",
        "description": "Parse a Content-Security-Policy header into normalized directives and fallbacks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "string", "description": "Raw CSP header value."},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "analyze_headers",
        "description": "Score HTTP response headers across XSS, clickjacking, MIME, HSTS, and CORS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "object", "description": "HTTP response header name/value map."},
                "request_origin": {"type": "string", "description": "Optional client Origin header."},
            },
            "required": ["headers"],
        },
    },
    {
        "name": "check_cors",
        "description": "Audit CORS headers for wildcard+credentials, origin reflection, and header exposure.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "object"},
                "request_origin": {"type": "string"},
                "trusted_origins": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["headers"],
        },
    },
    {
        "name": "generate_hardened_headers",
        "description": "Generate hardened CSP/HSTS/Referrer/Permissions/CORS headers for a preset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": ["spa", "api", "static", "docs"]},
                "allowed_origins": {"type": "array", "items": {"type": "string"}},
                "connect_sources": {"type": "array", "items": {"type": "string"}},
                "img_sources": {"type": "array", "items": {"type": "string"}},
                "script_nonce": {"type": "string"},
                "allow_credentials": {"type": "boolean"},
                "report_uri": {"type": "string"},
            },
            "required": ["preset"],
        },
    },
    {
        "name": "compare_policies",
        "description": "Compare before and after HTTP security header policies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
                "request_origin": {"type": "string"},
            },
            "required": ["before", "after"],
        },
    },
]


def _norm_headers(headers: dict[str, Any]) -> dict[str, str]:
    if not isinstance(headers, dict):
        raise ValueError("headers must be a JSON object")
    out: dict[str, str] = {}
    for k, v in headers.items():
        if v is None:
            continue
        out[str(k).strip().lower()] = str(v).strip()
    return out


def _score_to_grade(score: int) -> str:
    if score >= 95:
        return "A+"
    if score >= 85:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    if score >= 40:
        return "D"
    return "F"


def _add_finding(
    findings: list[dict[str, Any]],
    rule_id: str,
    category: str,
    severity: str,
    penalty: int,
    message: str,
    remediation: str,
) -> None:
    findings.append({
        "id": rule_id,
        "category": category,
        "severity": severity,
        "penalty": penalty,
        "message": message,
        "remediation": remediation,
    })


def parse_csp(policy: str) -> dict[str, Any]:
    """Parse a raw Content-Security-Policy header string."""
    if not isinstance(policy, str):
        raise ValueError("policy must be a string")
    directives: dict[str, list[str]] = {}
    duplicates: list[str] = []
    unknown: list[str] = []
    for raw_part in policy.split(";"):
        part = raw_part.strip()
        if not part:
            continue
        tokens = part.split()
        name = tokens[0].lower()
        values = tokens[1:]
        if name in directives:
            duplicates.append(name)
            continue
        directives[name] = values
        if name not in _KNOWN_CSP_DIRECTIVES:
            unknown.append(name)

    effective: dict[str, list[str]] = {}
    for target, chain in _FALLBACK_CHAIN.items():
        for candidate in chain:
            if candidate in directives:
                effective[target] = list(directives[candidate])
                break

    has_nonce_or_hash = any(
        _NONCE_RE.match(val) or _HASH_RE.match(val)
        for val in effective.get("script-src", [])
    )
    return {
        "directive_count": len(directives),
        "directives": directives,
        "effective": effective,
        "duplicates": duplicates,
        "unknown_directives": unknown,
        "has_script_nonce_or_hash": has_nonce_or_hash,
    }


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def check_cors(
    headers: dict[str, Any],
    request_origin: str | None = None,
    trusted_origins: list[str] | None = None,
) -> dict[str, Any]:
    """Audit CORS headers for insecure combinations."""
    h = _norm_headers(headers)
    findings: list[dict[str, Any]] = []
    acao = h.get("access-control-allow-origin", "")
    acac = h.get("access-control-allow-credentials", "").lower()
    acam = [m.upper() for m in _split_csv(h.get("access-control-allow-methods", ""))]
    acah = [x.lower() for x in _split_csv(h.get("access-control-allow-headers", ""))]
    aceh = [x.lower() for x in _split_csv(h.get("access-control-expose-headers", ""))]
    vary = [x.lower() for x in _split_csv(h.get("vary", ""))]
    max_age_raw = h.get("access-control-max-age", "")
    trusted = {o.strip().lower() for o in (trusted_origins or []) if o.strip()}

    if not acao and not acac and not acam:
        return {
            "cors_enabled": False,
            "allow_origin": "",
            "allow_credentials": False,
            "risk_score": 0,
            "verdict": "pass",
            "findings": [],
        }

    if acao == "*" and acac == "true":
        _add_finding(
            findings, "CORS-WILDCARD-CREDS", "cors", "critical", 40,
            "Wildcard Access-Control-Allow-Origin combined with Allow-Credentials: true.",
            "Echo only explicitly allow-listed origins and include Vary: Origin.",
        )
    elif acao == "*":
        _add_finding(
            findings, "CORS-WILDCARD-ORIGIN", "cors", "medium", 12,
            "Wildcard Access-Control-Allow-Origin allows any website to read responses.",
            "Restrict to trusted origins for non-public APIs.",
        )

    if acao.lower() == "null":
        _add_finding(
            findings, "CORS-NULL-ORIGIN", "cors", "high", 25,
            "Allowing the 'null' origin enables sandboxed iframe bypasses.",
            "Remove 'null' from Access-Control-Allow-Origin.",
        )

    if request_origin and acao and acao != "*" and acao.lower() == request_origin.strip().lower():
        if trusted and acao.lower() not in trusted:
            _add_finding(
                findings, "CORS-REFLECTED-ORIGIN", "cors", "high", 25,
                f"Response reflects untrusted request origin '{request_origin}'.",
                "Validate Origin against a strict allow-list before reflecting.",
            )

    if acao and acao != "*" and "origin" not in vary:
        _add_finding(
            findings, "CORS-MISSING-VARY", "cors", "low", 5,
            "Dynamic Access-Control-Allow-Origin should include 'Vary: Origin'.",
            "Add 'Vary: Origin' to prevent shared-cache poisoning.",
        )

    if "*" in acam:
        _add_finding(
            findings, "CORS-WILDCARD-METHODS", "cors", "medium", 10,
            "Wildcard Access-Control-Allow-Methods allows all HTTP methods.",
            "Explicitly list only required methods (e.g., GET, POST).",
        )
    else:
        risky_m = [m for m in acam if m in _RISKY_CORS_METHODS]
        if risky_m and acao == "*":
            _add_finding(
                findings, "CORS-RISKY-METHODS", "cors", "medium", 10,
                f"Risky HTTP methods ({', '.join(risky_m)}) exposed with wildcard origin.",
                "Restrict origin or remove unnecessary mutating methods.",
            )

    if "*" in acah:
        _add_finding(
            findings, "CORS-WILDCARD-HEADERS", "cors", "medium", 8,
            "Wildcard Access-Control-Allow-Headers permits arbitrary request headers.",
            "Allow-list only required headers such as Content-Type and Authorization.",
        )

    exposed_sensitive = sorted(set(aceh) & _SENSITIVE_CORS_EXPOSE)
    if exposed_sensitive:
        _add_finding(
            findings, "CORS-EXPOSED-SENSITIVE", "cors", "high", 18,
            f"Sensitive headers exposed via Access-Control-Expose-Headers: {', '.join(exposed_sensitive)}.",
            "Remove credential or token headers from Expose-Headers.",
        )

    if max_age_raw:
        try:
            max_age = int(max_age_raw)
            if max_age > 86400:
                _add_finding(
                    findings, "CORS-LONG-MAX-AGE", "cors", "low", 4,
                    f"Access-Control-Max-Age ({max_age}s) exceeds recommended 86400s cap.",
                    "Lower Max-Age to 600-86400 seconds.",
                )
        except ValueError:
            _add_finding(
                findings, "CORS-INVALID-MAX-AGE", "cors", "low", 4,
                f"Non-integer Access-Control-Max-Age value: {max_age_raw}",
                "Set a valid non-negative integer in seconds.",
            )

    risk_score = min(100, sum(f["penalty"] for f in findings))
    verdict = "block" if any(f["severity"] == "critical" for f in findings) or risk_score >= 40 else (
        "warn" if findings else "pass"
    )
    return {
        "cors_enabled": True,
        "allow_origin": acao,
        "allow_credentials": acac == "true",
        "risk_score": risk_score,
        "verdict": verdict,
        "findings": findings,
    }


def analyze_headers(headers: dict[str, Any], request_origin: str | None = None) -> dict[str, Any]:
    """Score HTTP response headers for XSS, clickjacking, MIME, transport, and CORS risks."""
    h = _norm_headers(headers)
    findings: list[dict[str, Any]] = []
    risk_breakdown = {"xss": 0, "clickjacking": 0, "mime": 0, "transport": 0, "privacy": 0, "cors": 0}

    csp_raw = h.get("content-security-policy", "")
    parsed_csp = parse_csp(csp_raw) if csp_raw else None
    if not csp_raw:
        _add_finding(
            findings, "CSP-MISSING", "xss", "high", 25,
            "Missing Content-Security-Policy header.",
            "Deploy a restrictive CSP starting with default-src 'self' and object-src 'none'.",
        )
        risk_breakdown["xss"] += 25
    elif parsed_csp is not None:
        eff = parsed_csp["effective"]
        script_src = eff.get("script-src", [])
        if not script_src:
            _add_finding(
                findings, "CSP-NO-SCRIPT-SRC", "xss", "medium", 12,
                "Neither script-src nor default-src is defined.",
                "Define default-src 'self' or explicit script-src rules.",
            )
            risk_breakdown["xss"] += 12
        for token in script_src:
            tok_l = token.lower()
            if tok_l in _RISKY_CSP_TOKENS:
                sev, pen, msg = _RISKY_CSP_TOKENS[tok_l]
                if tok_l == "'unsafe-inline'" and parsed_csp["has_script_nonce_or_hash"]:
                    continue
                _add_finding(
                    findings, f"CSP-SCRIPT-{tok_l.strip(chr(39)).upper().replace(':', '')}", "xss", sev, pen,
                    f"script-src contains {token}: {msg}",
                    "Use nonces/hashes or strict allow-listed HTTPS origins.",
                )
                risk_breakdown["xss"] += pen
        if "object-src" not in eff or "'none'" not in [x.lower() for x in eff.get("object-src", [])]:
            _add_finding(
                findings, "CSP-OBJECT-SRC", "xss", "medium", 6,
                "object-src is not set to 'none'.",
                "Add object-src 'none' to disable legacy plugin execution.",
            )
            risk_breakdown["xss"] += 6
        if "base-uri" not in eff:
            _add_finding(
                findings, "CSP-BASE-URI", "xss", "low", 4,
                "base-uri directive is missing.",
                "Set base-uri 'self' or 'none' to prevent base-tag injection.",
            )
            risk_breakdown["xss"] += 4
        if parsed_csp["duplicates"]:
            _add_finding(
                findings, "CSP-DUPLICATE-DIRECTIVE", "xss", "low", 3,
                f"Duplicate CSP directives ignored by browsers: {', '.join(parsed_csp['duplicates'])}.",
                "Deduplicate CSP directives.",
            )
            risk_breakdown["xss"] += 3

    xfo = h.get("x-frame-options", "").upper()
    has_frame_ancestors = bool(parsed_csp and "frame-ancestors" in parsed_csp["directives"])
    if not xfo and not has_frame_ancestors:
        _add_finding(
            findings, "CLICKJACK-MISSING", "clickjacking", "medium", 12,
            "Missing both X-Frame-Options and CSP frame-ancestors.",
            "Add frame-ancestors 'none' (CSP) and X-Frame-Options: DENY.",
        )
        risk_breakdown["clickjacking"] += 12
    elif xfo and xfo not in ("DENY", "SAMEORIGIN"):
        _add_finding(
            findings, "CLICKJACK-WEAK-XFO", "clickjacking", "medium", 8,
            f"Non-standard or weak X-Frame-Options value: {xfo}.",
            "Use DENY or SAMEORIGIN and prefer CSP frame-ancestors.",
        )
        risk_breakdown["clickjacking"] += 8

    xcto = h.get("x-content-type-options", "").lower()
    if xcto != "nosniff":
        _add_finding(
            findings, "MIME-NOSNIFF-MISSING", "mime", "medium", 10,
            "X-Content-Type-Options is not set to 'nosniff'.",
            "Set X-Content-Type-Options: nosniff on all responses.",
        )
        risk_breakdown["mime"] += 10

    hsts = h.get("strict-transport-security", "")
    if not hsts:
        _add_finding(
            findings, "HSTS-MISSING", "transport", "medium", 12,
            "Missing Strict-Transport-Security header.",
            "Enable HSTS with max-age=31536000; includeSubDomains.",
        )
        risk_breakdown["transport"] += 12
    else:
        m = _MAX_AGE_RE.search(hsts)
        if not m or int(m.group(1)) < 15768000:
            _add_finding(
                findings, "HSTS-SHORT-MAX-AGE", "transport", "low", 5,
                "HSTS max-age is shorter than 6 months (15768000s).",
                "Increase HSTS max-age to at least 31536000 seconds.",
            )
            risk_breakdown["transport"] += 5

    if "referrer-policy" not in h:
        _add_finding(
            findings, "REFERRER-MISSING", "privacy", "low", 5,
            "Missing Referrer-Policy header.",
            "Set Referrer-Policy: strict-origin-when-cross-origin or no-referrer.",
        )
        risk_breakdown["privacy"] += 5

    if "permissions-policy" not in h:
        _add_finding(
            findings, "PERMISSIONS-MISSING", "privacy", "low", 5,
            "Missing Permissions-Policy header.",
            "Restrict unused browser APIs via Permissions-Policy.",
        )
        risk_breakdown["privacy"] += 5

    cors_report = check_cors(h, request_origin=request_origin)
    for cf in cors_report["findings"]:
        findings.append(cf)
        risk_breakdown["cors"] += cf["penalty"]

    total_penalty = sum(f["penalty"] for f in findings)
    score = max(0, 100 - min(100, total_penalty))
    return {
        "score": score,
        "grade": _score_to_grade(score),
        "risk_breakdown": risk_breakdown,
        "findings_count": len(findings),
        "findings": findings,
        "cors": cors_report,
        "csp": parsed_csp,
    }


def generate_hardened_headers(
    preset: str = "spa",
    allowed_origins: list[str] | None = None,
    connect_sources: list[str] | None = None,
    img_sources: list[str] | None = None,
    script_nonce: str | None = None,
    allow_credentials: bool = False,
    report_uri: str | None = None,
) -> dict[str, Any]:
    """Generate a hardened HTTP security header set for the given preset."""
    norm_preset = preset.strip().lower()
    if norm_preset not in _PRESETS:
        raise ValueError(f"Unsupported preset: {preset}. Expected one of {sorted(_PRESETS)}")
    headers = dict(_PRESETS[norm_preset])
    parsed = parse_csp(headers["Content-Security-Policy"])
    dirs = parsed["directives"]

    if script_nonce:
        clean_nonce = script_nonce.strip()
        dirs.setdefault("script-src", ["'self'"])
        token = f"'nonce-{clean_nonce}'"
        if token not in dirs["script-src"]:
            dirs["script-src"].append(token)
    if connect_sources:
        dirs.setdefault("connect-src", ["'self'"])
        for src in connect_sources:
            s = str(src).strip()
            if s and s not in dirs["connect-src"]:
                dirs["connect-src"].append(s)
    if img_sources:
        dirs.setdefault("img-src", ["'self'"])
        for src in img_sources:
            s = str(src).strip()
            if s and s not in dirs["img-src"]:
                dirs["img-src"].append(s)
    if report_uri:
        dirs["report-uri"] = [report_uri.strip()]

    headers["Content-Security-Policy"] = "; ".join(
        f"{k} {' '.join(v)}" if v else k for k, v in dirs.items()
    )

    if allowed_origins:
        origins = [str(o).strip() for o in allowed_origins if str(o).strip()]
        if "*" in origins and allow_credentials:
            raise ValueError("Cannot combine wildcard '*' origin with allow_credentials=True")
        if origins:
            headers["Access-Control-Allow-Origin"] = origins[0]
            headers["Vary"] = "Origin"
            if allow_credentials:
                headers["Access-Control-Allow-Credentials"] = "true"
            headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
            headers["Access-Control-Max-Age"] = "3600"

    evaluation = analyze_headers(headers)
    return {
        "preset": norm_preset,
        "headers": headers,
        "score": evaluation["score"],
        "grade": evaluation["grade"],
        "allowed_origins": allowed_origins or [],
    }


def compare_policies(
    before: dict[str, Any],
    after: dict[str, Any],
    request_origin: str | None = None,
) -> dict[str, Any]:
    """Compare two HTTP security header maps before and after hardening."""
    res_before = analyze_headers(before, request_origin=request_origin)
    res_after = analyze_headers(after, request_origin=request_origin)
    ids_before = {f["id"] for f in res_before["findings"]}
    ids_after = {f["id"] for f in res_after["findings"]}
    resolved = sorted(ids_before - ids_after)
    regressions = sorted(ids_after - ids_before)

    csp_b = res_before["csp"]["directives"] if res_before["csp"] else {}
    csp_a = res_after["csp"]["directives"] if res_after["csp"] else {}
    csp_changes: dict[str, Any] = {"added": [], "removed": [], "modified": []}
    for key in sorted(set(csp_b) | set(csp_a)):
        if key not in csp_b:
            csp_changes["added"].append({"directive": key, "after": csp_a[key]})
        elif key not in csp_a:
            csp_changes["removed"].append({"directive": key, "before": csp_b[key]})
        elif csp_b[key] != csp_a[key]:
            csp_changes["modified"].append({"directive": key, "before": csp_b[key], "after": csp_a[key]})

    return {
        "before_score": res_before["score"],
        "after_score": res_after["score"],
        "score_delta": res_after["score"] - res_before["score"],
        "before_grade": res_before["grade"],
        "after_grade": res_after["grade"],
        "resolved_findings": resolved,
        "regressions": regressions,
        "csp_changes": csp_changes,
        "cors_delta": {
            "before_risk": res_before["cors"]["risk_score"],
            "after_risk": res_after["cors"]["risk_score"],
            "delta": res_after["cors"]["risk_score"] - res_before["cors"]["risk_score"],
        },
        "improved": res_after["score"] > res_before["score"] and not regressions,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_csp":
            result = parse_csp(args["policy"])
        elif tool_name == "analyze_headers":
            result = analyze_headers(args["headers"], request_origin=args.get("request_origin"))
        elif tool_name == "check_cors":
            result = check_cors(
                args["headers"],
                request_origin=args.get("request_origin"),
                trusted_origins=args.get("trusted_origins"),
            )
        elif tool_name == "generate_hardened_headers":
            result = generate_hardened_headers(
                preset=str(args.get("preset", "spa")),
                allowed_origins=args.get("allowed_origins"),
                connect_sources=args.get("connect_sources"),
                img_sources=args.get("img_sources"),
                script_nonce=args.get("script_nonce"),
                allow_credentials=bool(args.get("allow_credentials", False)),
                report_uri=args.get("report_uri"),
            )
        elif tool_name == "compare_policies":
            result = compare_policies(args["before"], args["after"], request_origin=args.get("request_origin"))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="CSP & CORS security hardener")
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
