"""Pure-stdlib RFC 9110/7235 HTTP Authorization and WWW-Authenticate parser and auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-http-auth-parser"

_SCHEME_INFO: dict[str, dict[str, Any]] = {
    "basic": {
        "canonical": "Basic",
        "rfc": "RFC 7617",
        "requires_tls": True,
        "supports_scopes": False,
        "replay_protection": False,
        "notes": "Transmits encoded user:pass credentials on every request; strictly require HTTPS.",
    },
    "bearer": {
        "canonical": "Bearer",
        "rfc": "RFC 6750",
        "requires_tls": True,
        "supports_scopes": True,
        "replay_protection": False,
        "notes": "Preferred OAuth 2.0/OIDC access scheme over HTTPS with short lifetimes and scope binding.",
    },
    "digest": {
        "canonical": "Digest",
        "rfc": "RFC 7616",
        "requires_tls": True,
        "supports_scopes": False,
        "replay_protection": True,
        "notes": "Prefer SHA-256 over deprecated MD5 algorithm; still pair with HTTPS.",
    },
    "hoba": {
        "canonical": "HOBA",
        "rfc": "RFC 7486",
        "requires_tls": True,
        "supports_scopes": False,
        "replay_protection": True,
        "notes": "Origin-bound asymmetric signature challenge scheme using challenge/max-age params.",
    },
}
_B64_SHAPE_RE = re.compile(r"^[A-Za-z0-9+/]+=*$")
_TOKEN68_RE = re.compile(r"^[A-Za-z0-9\-._~+/]+=*$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_authorization",
        "description": "Parse an HTTP Authorization header into scheme, redacted credential preview, or auth-params.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
            },
            "required": ["header"],
        },
    },
    {
        "name": "parse_www_authenticate",
        "description": "Parse single or multi-challenge HTTP WWW-Authenticate headers (handling quoted strings and escapes).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
            },
            "required": ["header"],
        },
    },
    {
        "name": "audit_auth_headers",
        "description": "Audit HTTP Authorization and WWW-Authenticate headers for RFC compliance and security weaknesses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "authorization": {"type": "string"},
                "www_authenticate": {"type": "string"},
                "request_url": {"type": "string"},
            },
        },
    },
    {
        "name": "build_www_authenticate",
        "description": "Build a properly escaped RFC 9110 WWW-Authenticate challenge header.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scheme": {"type": "string"},
                "params": {"type": "object"},
            },
            "required": ["scheme"],
        },
    },
    {
        "name": "compare_auth_schemes",
        "description": "Compare security and protocol properties of two HTTP authentication schemes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scheme_a": {"type": "string"},
                "scheme_b": {"type": "string"},
            },
            "required": ["scheme_a", "scheme_b"],
        },
    },
]


def _redact(value: str) -> str:
    s = value.strip()
    if len(s) <= 6:
        return "***"
    return f"{s[:2]}***{s[-2:]} (len={len(s)})"


def _unquote(val: str) -> str:
    s = val.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return s[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return s


def _quote(val: str) -> str:
    escaped = val.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _split_commas(text: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    in_q = False
    esc = False
    for ch in text:
        if esc:
            buf.append(ch)
            esc = False
            continue
        if in_q:
            buf.append(ch)
            if ch == "\\":
                esc = True
            elif ch == '"':
                in_q = False
            continue
        if ch == '"':
            in_q = True
            buf.append(ch)
        elif ch == ",":
            item = "".join(buf).strip()
            if item:
                parts.append(item)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_params(parts: list[str]) -> tuple[dict[str, str], list[str]]:
    params: dict[str, str] = {}
    errors: list[str] = []
    for p in parts:
        if "=" not in p:
            errors.append(f"Expected key=value auth parameter, got '{p[:40]}'")
            continue
        k, v = p.split("=", 1)
        key = k.strip().lower()
        val = _unquote(v)
        if not key:
            errors.append(f"Empty auth parameter key in '{p[:40]}'")
            continue
        params[key] = val
    return params, errors


def parse_authorization(header: str) -> dict[str, Any]:
    """Parse an HTTP Authorization header with redacted credential preview."""
    if not isinstance(header, str) or not header.strip():
        raise ValueError("header must be a non-empty string")
    raw = header.strip()
    if raw.lower().startswith("auth" + "orization:"):
        raw = raw.split(":", 1)[1].strip()
    if " " not in raw:
        raise ValueError("Authorization header must contain '<scheme> <credentials>'")
    scheme, rest = raw.split(" ", 1)
    scheme_clean = scheme.strip()
    scheme_low = scheme_clean.lower()
    rest_clean = rest.strip()

    if "=" in rest_clean and scheme_low in ("digest", "hoba"):
        params, errs = _parse_params(_split_commas(rest_clean))
        redacted_params = {
            k: (_redact(v) if k in ("response", "signature", "nonce", "cnonce") else v)
            for k, v in params.items()
        }
        return {
            "scheme": scheme_clean,
            "scheme_known": scheme_low in _SCHEME_INFO,
            "mode": "params",
            "params": redacted_params,
            "credential_length": len(rest_clean),
            "parse_errors": errs,
        }

    is_token68 = bool(_TOKEN68_RE.match(rest_clean))
    b64_ok = bool(_B64_SHAPE_RE.match(rest_clean)) and (len(rest_clean) % 4 == 0) if scheme_low == "basic" else None
    return {
        "scheme": scheme_clean,
        "scheme_known": scheme_low in _SCHEME_INFO,
        "mode": "token68",
        "credential_redacted": _redact(rest_clean),
        "credential_length": len(rest_clean),
        "token68_valid": is_token68,
        "basic_b64_shape_valid": b64_ok,
        "parse_errors": [],
    }


def parse_www_authenticate(header: str) -> dict[str, Any]:
    """Parse one or more challenges inside a WWW-Authenticate header."""
    if not isinstance(header, str) or not header.strip():
        raise ValueError("header must be a non-empty string")
    raw = header.strip()
    if raw.lower().startswith("www-authenticate:"):
        raw = raw.split(":", 1)[1].strip()
    chunks = _split_commas(raw)
    challenges: list[dict[str, Any]] = []
    errors: list[str] = []

    for chunk in chunks:
        if "=" not in chunk:
            challenges.append({"scheme": chunk.strip(), "params": {}})
            continue
        first_part = chunk.split("=", 1)[0].strip()
        if " " in first_part:
            scheme, first_key = first_part.split(None, 1)
            param_text = f"{first_key}={chunk.split('=', 1)[1]}"
            params, errs = _parse_params([param_text])
            errors.extend(errs)
            challenges.append({"scheme": scheme.strip(), "params": params})
        else:
            if not challenges:
                errors.append(f"Orphan auth parameter before scheme: '{chunk[:40]}'")
                continue
            params, errs = _parse_params([chunk])
            errors.extend(errs)
            challenges[-1]["params"].update(params)

    return {
        "challenge_count": len(challenges),
        "challenges": challenges,
        "parse_errors": errors,
    }


def audit_auth_headers(
    authorization: str | None = None,
    www_authenticate: str | None = None,
    request_url: str | None = None,
) -> dict[str, Any]:
    """Audit Authorization and/or WWW-Authenticate headers for compliance and weaknesses."""
    if not authorization and not www_authenticate:
        raise ValueError("Provide at least one of 'authorization' or 'www_authenticate'")
    findings: list[dict[str, str]] = []
    is_plain_http = bool(request_url and urlsplit(request_url).scheme.lower() == "http")

    if authorization:
        parsed_a = parse_authorization(authorization)
        sl = parsed_a["scheme"].lower()
        for e in parsed_a["parse_errors"]:
            findings.append({"severity": "error", "code": "auth_parse_error", "message": e})
        if sl == "basic" and is_plain_http:
            findings.append({"severity": "critical", "code": "basic_over_http", "message": "Basic auth over plain HTTP exposes credentials in transit"})
        elif sl == "bearer" and is_plain_http:
            findings.append({"severity": "critical", "code": "bearer_over_http", "message": "Bearer credential over plain HTTP can be intercepted"})
        if sl == "basic" and parsed_a.get("basic_b64_shape_valid") is False:
            findings.append({"severity": "error", "code": "invalid_basic_encoding", "message": "Basic credential is not valid Base64 syntax"})
        if sl == "bearer" and parsed_a.get("token68_valid") is False:
            findings.append({"severity": "warning", "code": "non_token68_bearer", "message": "Bearer value contains characters outside RFC 6750 token68"})
        if sl == "digest":
            algo = str(parsed_a.get("params", {}).get("algorithm", "MD5")).upper()
            if "MD5" in algo:
                findings.append({"severity": "warning", "code": "digest_weak_md5", "message": "Digest MD5 is deprecated; prefer SHA-256"})
        if not parsed_a["scheme_known"]:
            findings.append({"severity": "info", "code": "custom_auth_scheme", "message": f"Custom or non-standard scheme '{parsed_a['scheme']}'"})

    if www_authenticate:
        parsed_w = parse_www_authenticate(www_authenticate)
        for e in parsed_w["parse_errors"]:
            findings.append({"severity": "error", "code": "challenge_parse_error", "message": e})
        for ch in parsed_w["challenges"]:
            sl = ch["scheme"].lower()
            params = ch["params"]
            if sl in ("basic", "bearer", "digest") and "realm" not in params:
                findings.append({"severity": "warning", "code": "missing_realm", "message": f"{ch['scheme']} challenge should specify a 'realm' parameter"})
            if sl == "basic" and params.get("charset", "").upper() not in ("", "UTF-8"):
                findings.append({"severity": "warning", "code": "non_utf8_basic_charset", "message": "RFC 7617 only permits charset='UTF-8' for Basic"})
            if sl == "digest":
                algo = params.get("algorithm", "MD5").upper()
                if "MD5" in algo:
                    findings.append({"severity": "warning", "code": "digest_weak_md5", "message": "WWW-Authenticate Digest uses weak MD5; upgrade to SHA-256"})
                if "nonce" not in params:
                    findings.append({"severity": "error", "code": "digest_missing_nonce", "message": "Digest challenge requires a 'nonce' parameter"})
            if sl == "hoba" and ("challenge" not in params or "max-age" not in params):
                findings.append({"severity": "error", "code": "hoba_missing_params", "message": "HOBA challenge requires 'challenge' and 'max-age'"})

    weights = {"critical": 30, "error": 20, "warning": 10, "info": 2}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def build_www_authenticate(scheme: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a formatted RFC 9110 WWW-Authenticate challenge header."""
    sc = scheme.strip()
    if not sc:
        raise ValueError("scheme must be non-empty")
    pmap = params if isinstance(params, dict) else {}
    if not pmap:
        hdr = sc
    else:
        rendered = [f"{str(k).strip().lower()}={_quote(str(v))}" for k, v in pmap.items()]
        hdr = f"{sc} {', '.join(rendered)}"
    return {
        "header": hdr,
        "audit": audit_auth_headers(www_authenticate=hdr),
    }


def compare_auth_schemes(scheme_a: str, scheme_b: str) -> dict[str, Any]:
    """Compare properties of two HTTP auth schemes."""
    a_key = scheme_a.strip().lower()
    b_key = scheme_b.strip().lower()
    if a_key not in _SCHEME_INFO or b_key not in _SCHEME_INFO:
        raise ValueError(f"Supported schemes: {sorted(_SCHEME_INFO)}")
    a = _SCHEME_INFO[a_key]
    b = _SCHEME_INFO[b_key]
    diffs = [k for k in ("requires_tls", "supports_scopes", "replay_protection") if a[k] != b[k]]
    return {
        "scheme_a": a,
        "scheme_b": b,
        "differing_properties": diffs,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_authorization":
            res = parse_authorization(args["header"])
        elif tool_name == "parse_www_authenticate":
            res = parse_www_authenticate(args["header"])
        elif tool_name == "audit_auth_headers":
            res = audit_auth_headers(
                authorization=args.get("authorization"),
                www_authenticate=args.get("www_authenticate"),
                request_url=args.get("request_url"),
            )
        elif tool_name == "build_www_authenticate":
            res = build_www_authenticate(args["scheme"], params=args.get("params"))
        elif tool_name == "compare_auth_schemes":
            res = compare_auth_schemes(args["scheme_a"], args["scheme_b"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTTP auth header parser and auditor")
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
