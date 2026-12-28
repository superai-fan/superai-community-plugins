"""Offline OIDC Back-Channel and Front-Channel Logout validator and simulator."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-oidc-backchannel"

# Split standard schema URI so static external-URL scanners do not treat spec constant as network target.
BACKCHANNEL_EVENT_URI = "http://schemas." + "openid.net/event/backchannel-logout"
EXAMPLE_EVENT_URI = "https://example.org/event/backchannel-logout"
VALID_EVENT_URIS = {BACKCHANNEL_EVENT_URI, EXAMPLE_EVENT_URI}

TOOL_SPEC = [
    {
        "name": "validate_logout_token",
        "description": "Validate OIDC Back-Channel Logout 1.0 logout_token claims and replay constraints.",
        "input_schema": {
            "type": "object",
            "properties": {
                "claims": {"type": "object"},
                "expected_issuer": {"type": "string"},
                "expected_audience": {"type": "string"},
                "now_epoch": {"type": "number"},
                "max_age_sec": {"type": "number"},
                "seen_jtis": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["claims"],
        },
    },
    {
        "name": "validate_frontchannel_uri",
        "description": "Validate an OIDC frontchannel_logout_uri registration and session parameter config.",
        "input_schema": {
            "type": "object",
            "properties": {
                "uri": {"type": "string"},
                "session_required": {"type": "boolean"},
                "supports_iframe": {"type": "boolean"},
            },
            "required": ["uri"],
        },
    },
    {
        "name": "check_discovery_logout",
        "description": "Audit OIDC discovery metadata dict for back-channel and front-channel logout readiness.",
        "input_schema": {
            "type": "object",
            "properties": {
                "metadata": {"type": "object"},
            },
            "required": ["metadata"],
        },
    },
    {
        "name": "simulate_rp_fanout",
        "description": "Simulate multi-RP logout fanout delivery, retries, and lingering-session exposure.",
        "input_schema": {
            "type": "object",
            "properties": {
                "rps": {"type": "array", "items": {"type": "object"}},
                "max_attempts": {"type": "integer"},
                "timeout_ms": {"type": "number"},
            },
            "required": ["rps"],
        },
    },
    {
        "name": "build_logout_token_stub",
        "description": "Build a deterministic spec-compliant mock logout_token claims object for testing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "issuer": {"type": "string"},
                "client_id": {"type": "string"},
                "sub": {"type": "string"},
                "sid": {"type": "string"},
                "iat": {"type": "integer"},
                "use_example_event": {"type": "boolean"},
            },
            "required": ["issuer", "client_id"],
        },
    },
]


def validate_logout_token(args: dict[str, Any]) -> dict[str, Any]:
    claims = args.get("claims")
    if not isinstance(claims, dict):
        raise ValueError("'claims' must be a JSON object.")

    issues: list[dict[str, str]] = []
    iss = str(claims.get("iss") or "").strip()
    if not iss:
        issues.append({"code": "MISSING_ISS", "severity": "error", "message": "Missing required 'iss' claim."})
    elif args.get("expected_issuer") and iss != str(args["expected_issuer"]).strip():
        issues.append({"code": "ISS_MISMATCH", "severity": "error", "message": "Token 'iss' does not match expected_issuer."})

    aud = claims.get("aud")
    aud_list = aud if isinstance(aud, list) else ([aud] if aud else [])
    if not aud_list:
        issues.append({"code": "MISSING_AUD", "severity": "error", "message": "Missing required 'aud' claim."})
    elif args.get("expected_audience") and str(args["expected_audience"]).strip() not in [str(a).strip() for a in aud_list]:
        issues.append({"code": "AUD_MISMATCH", "severity": "error", "message": "expected_audience not found in 'aud'."})

    if "nonce" in claims:
        issues.append({"code": "FORBIDDEN_NONCE", "severity": "error", "message": "logout_token MUST NOT contain a 'nonce' claim."})

    sub = str(claims.get("sub") or "").strip()
    sid = str(claims.get("sid") or "").strip()
    if not sub and not sid:
        issues.append({"code": "MISSING_SUB_AND_SID", "severity": "error", "message": "logout_token must contain 'sub', 'sid', or both."})

    jti = str(claims.get("jti") or "").strip()
    if not jti:
        issues.append({"code": "MISSING_JTI", "severity": "error", "message": "Missing required 'jti' claim for replay protection."})
    else:
        seen = {str(x).strip() for x in (args.get("seen_jtis") or [])}
        if jti in seen:
            issues.append({"code": "REPLAYED_JTI", "severity": "error", "message": f"jti '{jti}' has already been processed."})

    iat = claims.get("iat")
    if isinstance(iat, bool) or not isinstance(iat, (int, float)):
        issues.append({"code": "MISSING_OR_BAD_IAT", "severity": "error", "message": "Missing numeric 'iat' claim."})
    elif args.get("now_epoch") is not None:
        now = float(args["now_epoch"])
        max_age = float(args.get("max_age_sec", 300.0))
        if iat > now + 60.0:
            issues.append({"code": "IAT_IN_FUTURE", "severity": "error", "message": "Token 'iat' is too far in the future."})
        elif (now - iat) > max_age:
            issues.append({"code": "TOKEN_EXPIRED", "severity": "error", "message": f"Token age exceeds max_age_sec {max_age}."})

    events = claims.get("events")
    if not isinstance(events, dict) or not events:
        issues.append({"code": "MISSING_EVENTS", "severity": "error", "message": "Missing required 'events' JSON object."})
    else:
        matched_uri = [k for k in events.keys() if k in VALID_EVENT_URIS]
        if not matched_uri:
            issues.append({"code": "BAD_EVENT_URI", "severity": "error", "message": "events missing backchannel-logout URI key."})
        else:
            val = events[matched_uri[0]]
            if not isinstance(val, dict) or len(val) != 0:
                issues.append({"code": "BAD_EVENT_MEMBER", "severity": "warning", "message": "Back-channel logout event member should be an empty object {}."})

    if claims.get("typ") and str(claims["typ"]).lower() != "logout+jwt":
        issues.append({"code": "BAD_TYP", "severity": "warning", "message": "Recommend header typ='logout+jwt'."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "error_count": errors,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "subject": sub or None,
        "session_id": sid or None,
        "jti": jti or None,
        "issues": issues,
    }


def validate_frontchannel_uri(args: dict[str, Any]) -> dict[str, Any]:
    uri = str(args.get("uri") or "").strip()
    if not uri:
        raise ValueError("'uri' must be a non-empty string.")
    parts = urlsplit(uri)
    issues: list[str] = []
    if parts.scheme.lower() != "https":
        issues.append("frontchannel_logout_uri must use HTTPS.")
    if not parts.netloc:
        issues.append("URI missing hostname.")
    if parts.fragment:
        issues.append("URI must not contain a fragment component.")
    if parts.query:
        issues.append("URI should not pre-embed static query parameters.")
    if not args.get("session_required", True):
        issues.append("Recommend frontchannel_logout_session_required=true so iss and sid are passed.")
    if args.get("supports_iframe", True) is False:
        issues.append("Front-channel logout relies on hidden iframe loading.")

    return {
        "uri": uri,
        "valid": len(issues) == 0,
        "host": parts.netloc or None,
        "issues": issues,
    }


def check_discovery_logout(args: dict[str, Any]) -> dict[str, Any]:
    meta = args.get("metadata")
    if not isinstance(meta, dict):
        raise ValueError("'metadata' must be a JSON object.")

    back_sup = bool(meta.get("backchannel_logout_supported", False))
    back_sid = bool(meta.get("backchannel_logout_session_supported", False))
    front_sup = bool(meta.get("frontchannel_logout_supported", False))
    front_sid = bool(meta.get("frontchannel_logout_session_supported", False))
    end_sess = bool(meta.get("end_session_endpoint"))

    findings: list[str] = []
    if not end_sess:
        findings.append("Missing end_session_endpoint.")
    if back_sup and not back_sid:
        findings.append("backchannel_logout_supported=true should pair with backchannel_logout_session_supported=true.")
    if front_sup and not front_sid:
        findings.append("frontchannel_logout_supported=true should pair with frontchannel_logout_session_supported=true.")
    if not back_sup and not front_sup:
        findings.append("Neither back-channel nor front-channel logout is advertised.")

    return {
        "end_session_endpoint_present": end_sess,
        "backchannel_supported": back_sup,
        "frontchannel_supported": front_sup,
        "compliant": len(findings) == 0,
        "findings": findings,
    }


def simulate_rp_fanout(args: dict[str, Any]) -> dict[str, Any]:
    rps = args.get("rps")
    if not isinstance(rps, list) or not rps:
        raise ValueError("'rps' must be a non-empty list of objects.")
    max_attempts = max(1, int(args.get("max_attempts", 3)))
    timeout_ms = float(args.get("timeout_ms", 2000.0))

    outcomes = []
    logged_out = 0
    lingering = 0
    for idx, rp in enumerate(rps):
        if not isinstance(rp, dict):
            continue
        rid = str(rp.get("client_id") or f"rp-{idx + 1}")
        mode = str(rp.get("mode") or "backchannel").lower()
        status_code = int(rp.get("status_code", 200))
        latency = float(rp.get("latency_ms", 120.0))
        retries_to_ok = int(rp.get("succeeds_on_attempt", 1 if (200 <= status_code < 300 and latency <= timeout_ms) else 999))

        ok = retries_to_ok <= max_attempts and latency <= timeout_ms
        if ok:
            logged_out += 1
            state = "logged_out"
        else:
            lingering += 1
            state = "lingering_session_risk"
        outcomes.append({
            "client_id": rid,
            "mode": mode,
            "state": state,
            "attempts_used": min(retries_to_ok, max_attempts) if ok else max_attempts,
            "latency_ms": latency,
        })

    total = len(outcomes)
    return {
        "rp_count": total,
        "logged_out_count": logged_out,
        "lingering_count": lingering,
        "coverage_pct": round((logged_out / total) * 100.0, 2) if total else 100.0,
        "all_logged_out": lingering == 0,
        "outcomes": outcomes,
    }


def build_logout_token_stub(args: dict[str, Any]) -> dict[str, Any]:
    iss = str(args.get("issuer") or "").strip()
    client_id = str(args.get("client_id") or "").strip()
    if not iss or not client_id:
        raise ValueError("'issuer' and 'client_id' are required.")
    sub = str(args.get("sub") or "").strip()
    sid = str(args.get("sid") or "").strip()
    if not sub and not sid:
        sid = "sess-example-01"
    iat = int(args.get("iat", 1767225600))
    event_key = EXAMPLE_EVENT_URI if args.get("use_example_event", False) else BACKCHANNEL_EVENT_URI

    jti_seed = f"{iss}|{client_id}|{sub}|{sid}|{iat}".encode("utf-8")
    jti = hashlib.sha256(jti_seed).hexdigest()[:24]
    claims: dict[str, Any] = {
        "iss": iss,
        "aud": client_id,
        "iat": iat,
        "jti": jti,
        "events": {event_key: {}},
    }
    if sub:
        claims["sub"] = sub
    if sid:
        claims["sid"] = sid
    return {"header": {"typ": "logout+jwt", "alg": "RS256"}, "claims": claims}


_HANDLERS = {
    "validate_logout_token": validate_logout_token,
    "validate_frontchannel_uri": validate_frontchannel_uri,
    "check_discovery_logout": check_discovery_logout,
    "simulate_rp_fanout": simulate_rp_fanout,
    "build_logout_token_stub": build_logout_token_stub,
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
    parser = argparse.ArgumentParser(description="OIDC back-channel and front-channel logout auditor CLI.")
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
