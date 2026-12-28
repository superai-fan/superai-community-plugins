"""Pure-stdlib HTTP caching and CDN freshness simulator, auditor, and advisor."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import sys
from typing import Any

PLUGIN_ID = "superai-http-cache-advisor"

_FLAG_DIRECTIVES: frozenset[str] = frozenset({
    "public",
    "private",
    "no-cache",
    "no-store",
    "no-transform",
    "must-revalidate",
    "proxy-revalidate",
    "must-understand",
    "immutable",
})
_INT_DIRECTIVES: frozenset[str] = frozenset({
    "max-age",
    "s-maxage",
    "stale-while-revalidate",
    "stale-if-error",
    "min-fresh",
    "max-stale",
})
_PROFILES: dict[str, dict[str, Any]] = {
    "hashed_static": {
        "cache_control": "public, max-age=31536000, immutable",
        "etag": "strong",
        "vary": ["Accept-Encoding"],
        "rationale": "Fingerprinted JS/CSS/font bundles can be cached for 1 year without revalidation.",
    },
    "unhashed_static": {
        "cache_control": "public, max-age=3600, stale-while-revalidate=86400",
        "etag": "strong",
        "vary": ["Accept-Encoding"],
        "rationale": "Short TTL with SWR avoids stale breakage while keeping CDN hit ratio high.",
    },
    "html_document": {
        "cache_control": "public, max-age=0, s-maxage=60, must-revalidate",
        "etag": "weak_or_strong",
        "vary": ["Accept-Encoding"],
        "rationale": "Always revalidate HTML in browsers while allowing brief shared CDN shielding.",
    },
    "public_api": {
        "cache_control": "public, max-age=30, s-maxage=300, stale-while-revalidate=60",
        "etag": "strong",
        "vary": ["Accept-Encoding", "Accept"],
        "rationale": "Short browser TTL with longer edge TTL and background refresh.",
    },
    "private_api": {
        "cache_control": "private, max-age=0, must-revalidate",
        "etag": "strong",
        "vary": ["Authorization", "Accept-Encoding"],
        "rationale": "Prevent shared CDN storage of user-specific responses while enabling 304 checks.",
    },
    "sensitive_auth": {
        "cache_control": "no-store, private",
        "etag": "none",
        "vary": ["Authorization", "Cookie"],
        "rationale": "Never persist sensitive auth or account-secret responses in any cache.",
    },
    "media_asset": {
        "cache_control": "public, max-age=604800, stale-while-revalidate=86400",
        "etag": "strong",
        "vary": [],
        "rationale": "Images and media assets benefit from multi-day browser and CDN caching.",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_cache_headers",
        "description": "Parse HTTP Cache-Control, Expires, ETag, Last-Modified, Vary, Age, and Date headers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "object", "description": "HTTP response header key/value map."},
            },
            "required": ["headers"],
        },
    },
    {
        "name": "compute_freshness",
        "description": "Compute effective freshness lifetime, remaining TTL, and SWR state for browser and CDN caches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "object"},
                "elapsed_seconds": {"type": "number"},
                "now": {"type": "string"},
            },
            "required": ["headers"],
        },
    },
    {
        "name": "audit_cache_policy",
        "description": "Audit HTTP caching headers for leakage risks, CDN fragmentation, conflicts, and weak validators.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "object"},
                "resource_type": {"type": "string"},
            },
            "required": ["headers"],
        },
    },
    {
        "name": "simulate_cache_requests",
        "description": "Replay a sequence of HTTP requests against a browser or shared CDN cache model.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "response_headers": {"type": "object"},
                "requests": {"type": "array", "items": {"type": "object"}},
                "shared_cache": {"type": "boolean"},
            },
            "required": ["response_headers", "requests"],
        },
    },
    {
        "name": "recommend_cache_header",
        "description": "Recommend an optimal Cache-Control, ETag, and Vary strategy for a resource profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {
                    "type": "string",
                    "enum": ["hashed_static", "unhashed_static", "html_document", "public_api", "private_api", "sensitive_auth", "media_asset"],
                },
            },
            "required": ["profile"],
        },
    },
]


def _lower_headers(headers: Any) -> dict[str, str]:
    if not isinstance(headers, dict):
        raise ValueError("headers must be an object mapping header names to values")
    return {str(k).strip().lower(): str(v).strip() for k, v in headers.items()}


def _parse_http_date(raw: str | None) -> datetime | None:
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    iso_cand = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        dt = datetime.fromisoformat(iso_cand)
    except ValueError:
        try:
            dt = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_cache_control(raw: str) -> tuple[dict[str, Any], list[str], list[str]]:
    directives: dict[str, Any] = {}
    unknown: list[str] = []
    warnings: list[str] = []
    if not raw:
        return directives, unknown, warnings
    for token in raw.split(","):
        part = token.strip()
        if not part:
            continue
        if "=" in part:
            k, v = part.split("=", 1)
            key = k.strip().lower()
            val = v.strip().strip('"')
        else:
            key = part.lower()
            val = None

        if key in _FLAG_DIRECTIVES:
            directives[key] = True if val is None else val
        elif key in _INT_DIRECTIVES:
            if val is None:
                warnings.append(f"Directive '{key}' expects an integer value")
                continue
            try:
                num = int(val)
                if num < 0:
                    warnings.append(f"Directive '{key}' has negative value {num}")
                directives[key] = max(0, num)
            except ValueError:
                warnings.append(f"Invalid integer for '{key}': '{val}'")
        else:
            unknown.append(key)
    return directives, unknown, warnings


def parse_cache_headers(headers: dict[str, Any]) -> dict[str, Any]:
    """Parse HTTP response caching headers into normalized structured fields."""
    h = _lower_headers(headers)
    cc_raw = h.get("cache-control", "")
    directives, unknown, warnings = _parse_cache_control(cc_raw)

    etag_raw = h.get("etag")
    etag_weak = bool(etag_raw and etag_raw.startswith("W/"))
    vary_raw = h.get("vary", "")
    vary = [v.strip().lower() for v in vary_raw.split(",") if v.strip()]

    age = 0
    if "age" in h:
        try:
            age = max(0, int(h["age"]))
        except ValueError:
            warnings.append(f"Invalid Age header value: '{h['age']}'")

    date_dt = _parse_http_date(h.get("date"))
    exp_dt = _parse_http_date(h.get("expires"))
    lm_dt = _parse_http_date(h.get("last-modified"))

    if "expires" in h and exp_dt is None and h["expires"] != "0":
        warnings.append(f"Unparseable Expires header: '{h['expires']}'")

    return {
        "cache_control_raw": cc_raw or None,
        "directives": directives,
        "unknown_directives": unknown,
        "age_seconds": age,
        "etag": etag_raw,
        "etag_weak": etag_weak,
        "last_modified": lm_dt.isoformat().replace("+00:00", "Z") if lm_dt else None,
        "date": date_dt.isoformat().replace("+00:00", "Z") if date_dt else None,
        "expires": exp_dt.isoformat().replace("+00:00", "Z") if exp_dt else None,
        "vary": vary,
        "has_set_cookie": "set-cookie" in h,
        "has_authorization_vary": "authorization" in vary,
        "parse_warnings": warnings,
    }


def _eval_scope_freshness(
    parsed: dict[str, Any],
    shared: bool,
    elapsed_seconds: float,
    now_dt: datetime | None,
) -> dict[str, Any]:
    d = parsed["directives"]
    current_age = max(0.0, float(parsed["age_seconds"]) + max(0.0, elapsed_seconds))
    swr = float(d.get("stale-while-revalidate", 0))
    sie = float(d.get("stale-if-error", 0))

    if d.get("no-store"):
        return {"cacheable": False, "state": "uncacheable_no_store", "freshness_lifetime_s": 0.0, "current_age_s": round(current_age, 2), "remaining_ttl_s": 0.0, "swr_remaining_s": 0.0}
    if shared and d.get("private"):
        return {"cacheable": False, "state": "uncacheable_private", "freshness_lifetime_s": 0.0, "current_age_s": round(current_age, 2), "remaining_ttl_s": 0.0, "swr_remaining_s": 0.0}
    if shared and "*" in parsed["vary"]:
        return {"cacheable": False, "state": "uncacheable_vary_star", "freshness_lifetime_s": 0.0, "current_age_s": round(current_age, 2), "remaining_ttl_s": 0.0, "swr_remaining_s": 0.0}

    lifetime: float | None = None
    source = "none"
    if shared and "s-maxage" in d:
        lifetime = float(d["s-maxage"])
        source = "s-maxage"
    elif "max-age" in d:
        lifetime = float(d["max-age"])
        source = "max-age"
    elif parsed["expires"]:
        exp_dt = _parse_http_date(parsed["expires"])
        ref_dt = _parse_http_date(parsed["date"]) or now_dt
        if exp_dt and ref_dt:
            lifetime = max(0.0, (exp_dt - ref_dt).total_seconds())
            source = "expires"

    if lifetime is None:
        return {"cacheable": False, "state": "heuristic_or_uncacheable", "freshness_lifetime_s": 0.0, "current_age_s": round(current_age, 2), "remaining_ttl_s": 0.0, "swr_remaining_s": 0.0, "lifetime_source": source}

    if d.get("no-cache"):
        return {"cacheable": True, "state": "requires_revalidation", "freshness_lifetime_s": round(lifetime, 2), "current_age_s": round(current_age, 2), "remaining_ttl_s": 0.0, "swr_remaining_s": 0.0, "lifetime_source": source}

    remaining = lifetime - current_age
    if remaining > 0.0:
        state = "fresh"
        swr_rem = swr
    elif swr > 0.0 and (current_age - lifetime) <= swr:
        state = "stale_usable_swr"
        swr_rem = swr - (current_age - lifetime)
    else:
        state = "stale_revalidate"
        swr_rem = 0.0

    return {
        "cacheable": True,
        "state": state,
        "lifetime_source": source,
        "freshness_lifetime_s": round(lifetime, 2),
        "current_age_s": round(current_age, 2),
        "remaining_ttl_s": round(max(0.0, remaining), 2),
        "swr_remaining_s": round(max(0.0, swr_rem), 2),
        "stale_if_error_s": round(sie, 2),
    }


def compute_freshness(
    headers: dict[str, Any],
    elapsed_seconds: float = 0.0,
    now: str | None = None,
) -> dict[str, Any]:
    """Compute freshness lifetime and state for browser and shared CDN caches."""
    parsed = parse_cache_headers(headers)
    now_dt = _parse_http_date(now) or datetime.now(timezone.utc)
    return {
        "parsed": parsed,
        "browser": _eval_scope_freshness(parsed, shared=False, elapsed_seconds=elapsed_seconds, now_dt=now_dt),
        "cdn": _eval_scope_freshness(parsed, shared=True, elapsed_seconds=elapsed_seconds, now_dt=now_dt),
    }


def audit_cache_policy(headers: dict[str, Any], resource_type: str = "generic") -> dict[str, Any]:
    """Audit caching headers for security, CDN efficiency, and directive conflicts."""
    parsed = parse_cache_headers(headers)
    d = parsed["directives"]
    findings: list[dict[str, str]] = []

    for w in parsed["parse_warnings"]:
        findings.append({"severity": "warning", "code": "parse_warning", "message": w})

    if d.get("public") and parsed["has_set_cookie"]:
        findings.append({"severity": "critical", "code": "public_with_set_cookie", "message": "Response is marked 'public' while setting cookies; risk of cross-user leakage on CDNs"})
    if d.get("public") and d.get("private"):
        findings.append({"severity": "error", "code": "conflicting_public_private", "message": "Conflicting 'public' and 'private' directives"})
    if d.get("no-store") and ("max-age" in d or "s-maxage" in d):
        findings.append({"severity": "warning", "code": "no_store_with_max_age", "message": "'no-store' overrides 'max-age'/'s-maxage'; remove redundant TTL"})
    if d.get("private") and "s-maxage" in d:
        findings.append({"severity": "warning", "code": "private_with_s_maxage", "message": "'s-maxage' is ignored by shared caches when 'private' is set"})
    if "*" in parsed["vary"]:
        findings.append({"severity": "warning", "code": "vary_star", "message": "'Vary: *' makes the response effectively uncacheable on shared CDNs"})
    if "user-agent" in parsed["vary"]:
        findings.append({"severity": "warning", "code": "vary_user_agent", "message": "'Vary: User-Agent' severely fragments CDN cache hit ratio"})
    if not parsed["cache_control_raw"] and not parsed["expires"]:
        findings.append({"severity": "warning", "code": "missing_cache_control", "message": "Missing Cache-Control and Expires headers; browsers may apply unpredictable heuristics"})
    if d.get("max-age", 0) >= 86400 and not d.get("immutable") and resource_type in ("static", "script", "stylesheet", "font"):
        findings.append({"severity": "info", "code": "consider_immutable", "message": "Add 'immutable' for fingerprinted long-lived static assets"})
    if not d.get("no-store") and not parsed["etag"] and not parsed["last_modified"]:
        findings.append({"severity": "info", "code": "missing_validators", "message": "Provide ETag or Last-Modified to support cheap 304 revalidation"})
    if parsed["etag_weak"] and d.get("immutable"):
        findings.append({"severity": "info", "code": "weak_etag_immutable", "message": "Strong ETag is preferred for immutable assets"})

    weights = {"critical": 30, "error": 20, "warning": 10, "info": 3}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "resource_type": resource_type,
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
        "parsed": parsed,
    }


def simulate_cache_requests(
    response_headers: dict[str, Any],
    requests: list[dict[str, Any]],
    shared_cache: bool = True,
) -> dict[str, Any]:
    """Simulate HIT / REVALIDATED_304 / MISS / BYPASS decisions over request timestamps."""
    if not isinstance(requests, list) or not requests:
        raise ValueError("requests must be a non-empty list of objects")
    parsed = parse_cache_headers(response_headers)
    vary_keys = [v for v in parsed["vary"] if v != "*"]
    store: dict[tuple[tuple[str, str], ...], float] = {}
    counts: dict[str, int] = {"HIT": 0, "REVALIDATED_304": 0, "MISS": 0, "BYPASS": 0}
    trace: list[dict[str, Any]] = []

    for idx, req in enumerate(requests):
        t = float(req.get("t", 0.0))
        req_hdrs = {str(k).lower(): str(v) for k, v in (req.get("headers") or {}).items()}
        vary_sig = tuple((k, req_hdrs.get(k, "")) for k in vary_keys)
        freshness = _eval_scope_freshness(parsed, shared=shared_cache, elapsed_seconds=0.0, now_dt=datetime.now(timezone.utc))

        if not freshness["cacheable"]:
            decision = "BYPASS"
        elif vary_sig not in store:
            decision = "MISS"
            store[vary_sig] = t
        else:
            age = t - store[vary_sig]
            state = _eval_scope_freshness(parsed, shared=shared_cache, elapsed_seconds=age, now_dt=datetime.now(timezone.utc))["state"]
            if state in ("fresh", "stale_usable_swr"):
                decision = "HIT"
            elif parsed["etag"] and req_hdrs.get("if-none-match") == parsed["etag"]:
                decision = "REVALIDATED_304"
                store[vary_sig] = t
            else:
                decision = "MISS"
                store[vary_sig] = t
        counts[decision] += 1
        trace.append({"index": idx, "t": t, "decision": decision, "vary_key": dict(vary_sig)})

    total = len(requests)
    hit_ratio = round(((counts["HIT"] + counts["REVALIDATED_304"]) / total) * 100.0, 2)
    return {
        "shared_cache": shared_cache,
        "total_requests": total,
        "counts": counts,
        "effective_hit_ratio_pct": hit_ratio,
        "trace": trace,
    }


def recommend_cache_header(profile: str) -> dict[str, Any]:
    """Return recommended caching headers for a common web resource profile."""
    key = profile.strip().lower()
    if key not in _PROFILES:
        raise ValueError(f"Unknown profile '{profile}'. Supported: {sorted(_PROFILES)}")
    return {"profile": key, **_PROFILES[key]}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_cache_headers":
            res = parse_cache_headers(args["headers"])
        elif tool_name == "compute_freshness":
            res = compute_freshness(
                args["headers"],
                elapsed_seconds=float(args.get("elapsed_seconds", 0.0)),
                now=args.get("now"),
            )
        elif tool_name == "audit_cache_policy":
            res = audit_cache_policy(args["headers"], resource_type=str(args.get("resource_type", "generic")))
        elif tool_name == "simulate_cache_requests":
            res = simulate_cache_requests(
                args["response_headers"],
                args["requests"],
                shared_cache=bool(args.get("shared_cache", True)),
            )
        elif tool_name == "recommend_cache_header":
            res = recommend_cache_header(str(args["profile"]))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTTP cache and CDN advisor")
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
