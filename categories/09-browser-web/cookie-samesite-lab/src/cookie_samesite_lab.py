"""Pure-stdlib HTTP Set-Cookie parser, security auditor, SameSite simulator, and hardener."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
import json
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-cookie-samesite-lab"

_MAX_COOKIE_BYTES = 4096
_MAX_AGE_CAP_SECONDS = 400 * 86400  # Browser 400-day persistent cookie cap
_SAFE_METHODS: frozenset[str] = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})
_VALID_SAMESITE: frozenset[str] = frozenset({"strict", "lax", "none"})
_VALID_PRIORITIES: frozenset[str] = frozenset({"low", "medium", "high"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_set_cookie",
        "description": "Parse one or more HTTP Set-Cookie header strings into structured cookie attributes and diagnostics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"description": "Single Set-Cookie string or list of Set-Cookie strings."},
            },
            "required": ["headers"],
        },
    },
    {
        "name": "audit_cookies",
        "description": "Security-audit Set-Cookie headers for Secure, HttpOnly, SameSite, prefix, domain, and Max-Age issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"description": "Single Set-Cookie string or list of Set-Cookie strings."},
                "request_url": {"type": "string", "description": "Optional origin URL that issued the cookies."},
            },
            "required": ["headers"],
        },
    },
    {
        "name": "explain_samesite",
        "description": "Explain whether a cookie is sent for a given request URL, initiator URL, method, and request type.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "set_cookie": {"type": "string"},
                "cookie_url": {"type": "string"},
                "request_url": {"type": "string"},
                "initiator_url": {"type": "string"},
                "method": {"type": "string"},
                "request_type": {"type": "string", "enum": ["navigate", "fetch", "img", "iframe", "form"]},
            },
            "required": ["set_cookie", "cookie_url", "request_url"],
        },
    },
    {
        "name": "simulate_cookie_jar",
        "description": "Simulate an offline browser cookie jar across sequences of HTTP responses and requests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "items": {"type": "object"}},
                "requests": {"type": "array", "items": {"type": "object"}},
                "now": {"type": "string", "description": "Optional ISO-8601 reference timestamp."},
            },
            "required": ["responses", "requests"],
        },
    },
    {
        "name": "harden_set_cookie",
        "description": "Generate hardened Set-Cookie header(s) enforcing Secure, HttpOnly, SameSite, Path=/, and optional __Host- prefix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"description": "Single Set-Cookie string or list of Set-Cookie strings."},
                "samesite": {"type": "string", "enum": ["Strict", "Lax", "None"]},
                "use_host_prefix": {"type": "boolean"},
                "max_age_cap": {"type": "integer"},
                "http_only": {"type": "boolean"},
            },
            "required": ["headers"],
        },
    },
]


def _as_header_list(raw: Any) -> list[str]:
    if isinstance(raw, str):
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        return lines
    if isinstance(raw, list):
        out = [str(item).strip() for item in raw if str(item).strip()]
        if not out:
            raise ValueError("headers list must not be empty")
        return out
    raise ValueError("headers must be a Set-Cookie string or list of strings")


def _strip_prefix(header: str) -> str:
    stripped = header.strip()
    if stripped.lower().startswith("set-cookie:"):
        return stripped.split(":", 1)[1].strip()
    return stripped


def _parse_datetime(raw: str | None) -> datetime | None:
    if not raw or not str(raw).strip():
        return None
    text = str(raw).strip()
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


def _default_path(url_path: str) -> str:
    if not url_path or not url_path.startswith("/"):
        return "/"
    if url_path == "/":
        return "/"
    last_slash = url_path.rfind("/")
    if last_slash <= 0:
        return "/"
    return url_path[:last_slash]


def _registrable_site(host: str) -> str:
    """Approximate registrable site (scheme-independent eTLD+1) offline."""
    clean = host.strip().lower().rstrip(".")
    if ":" in clean:
        clean = clean.split(":", 1)[0]
    parts = [p for p in clean.split(".") if p]
    if len(parts) <= 2:
        return clean
    two_part_tlds = {"co.uk", "org.uk", "gov.uk", "com.au", "net.au", "co.jp", "com.cn", "net.cn", "org.cn"}
    if ".".join(parts[-2:]) in two_part_tlds and len(parts) >= 3:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def _is_same_site(url_a: str, url_b: str) -> bool:
    sa = urlsplit(url_a)
    sb = urlsplit(url_b)
    if sa.scheme.lower() != sb.scheme.lower():
        return False
    return _registrable_site(sa.hostname or "") == _registrable_site(sb.hostname or "")


def _domain_matches(host: str, cookie_domain: str) -> bool:
    h = host.strip().lower().rstrip(".")
    d = cookie_domain.strip().lower().lstrip(".").rstrip(".")
    if not h or not d:
        return False
    return h == d or h.endswith(f".{d}")


def _path_matches(req_path: str, cookie_path: str) -> bool:
    rp = req_path or "/"
    cp = cookie_path or "/"
    if rp == cp:
        return True
    if rp.startswith(cp):
        if cp.endswith("/"):
            return True
        if len(rp) > len(cp) and rp[len(cp)] == "/":
            return True
    return False


def _parse_single_cookie(raw_header: str) -> dict[str, Any]:
    body = _strip_prefix(raw_header)
    if not body:
        raise ValueError("Empty Set-Cookie header")
    parts = [p.strip() for p in body.split(";")]
    nv = parts[0]
    if "=" not in nv:
        raise ValueError(f"Set-Cookie missing '=' in name-value pair: '{nv[:60]}'")
    name, value = nv.split("=", 1)
    name = name.strip()
    value = value.strip()
    if not name:
        raise ValueError("Set-Cookie has empty cookie name")

    attrs: dict[str, Any] = {
        "secure": False,
        "http_only": False,
        "partitioned": False,
        "same_site": None,
        "same_site_raw": None,
        "domain": None,
        "path": None,
        "max_age": None,
        "expires": None,
        "expires_iso": None,
        "priority": None,
    }
    syntax_warnings: list[str] = []
    unknown_attrs: list[str] = []

    for token in parts[1:]:
        if not token:
            continue
        if "=" in token:
            k, v = token.split("=", 1)
            key = k.strip().lower()
            val = v.strip()
        else:
            key = token.strip().lower()
            val = ""

        if key == "secure":
            attrs["secure"] = True
        elif key == "httponly":
            attrs["http_only"] = True
        elif key == "partitioned":
            attrs["partitioned"] = True
        elif key == "samesite":
            attrs["same_site_raw"] = val
            if val.lower() in _VALID_SAMESITE:
                attrs["same_site"] = val.capitalize()
            else:
                syntax_warnings.append(f"Invalid SameSite value '{val}'")
        elif key == "domain":
            attrs["domain"] = val.lstrip(".").lower() if val else None
            if not val:
                syntax_warnings.append("Empty Domain attribute")
        elif key == "path":
            attrs["path"] = val or None
            if val and not val.startswith("/"):
                syntax_warnings.append(f"Path '{val}' should start with '/'")
        elif key == "max-age":
            try:
                attrs["max_age"] = int(val)
            except ValueError:
                syntax_warnings.append(f"Invalid Max-Age value '{val}'")
        elif key == "expires":
            attrs["expires"] = val
            dt = _parse_datetime(val)
            if dt is None:
                syntax_warnings.append(f"Unparseable Expires date '{val}'")
            else:
                attrs["expires_iso"] = dt.isoformat().replace("+00:00", "Z")
        elif key == "priority":
            if val.lower() in _VALID_PRIORITIES:
                attrs["priority"] = val.capitalize()
            else:
                syntax_warnings.append(f"Invalid Priority value '{val}'")
        else:
            unknown_attrs.append(key)

    byte_size = len(f"{name}={value}".encode("utf-8"))
    if byte_size > _MAX_COOKIE_BYTES:
        syntax_warnings.append(f"Cookie size {byte_size} bytes exceeds RFC 6265 4096-byte limit")

    prefix = "__Host-" if name.startswith("__Host-") else "__Secure-" if name.startswith("__Secure-") else None
    is_persistent = (attrs["max_age"] is not None and attrs["max_age"] > 0) or attrs["expires_iso"] is not None
    return {
        "raw": body,
        "name": name,
        "value": value,
        "prefix": prefix,
        "byte_size": byte_size,
        "persistent": is_persistent,
        "attributes": attrs,
        "unknown_attributes": unknown_attrs,
        "syntax_warnings": syntax_warnings,
    }


def parse_set_cookie(headers: Any) -> dict[str, Any]:
    """Parse one or more Set-Cookie headers."""
    items = _as_header_list(headers)
    parsed = [_parse_single_cookie(h) for h in items]
    return {"count": len(parsed), "cookies": parsed}


def _audit_one(cookie: dict[str, Any], request_url: str | None = None) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    name = cookie["name"]
    attrs = cookie["attributes"]
    prefix = cookie["prefix"]

    for w in cookie["syntax_warnings"]:
        findings.append({"severity": "warning", "code": "syntax_warning", "cookie": name, "message": w})

    if not attrs["secure"]:
        findings.append({"severity": "high", "code": "missing_secure", "cookie": name, "message": "Missing 'Secure' attribute"})
    if not attrs["http_only"]:
        findings.append({"severity": "medium", "code": "missing_httponly", "cookie": name, "message": "Missing 'HttpOnly' attribute"})

    ss = attrs["same_site"]
    if ss is None:
        findings.append({"severity": "medium", "code": "missing_samesite", "cookie": name, "message": "Missing 'SameSite' attribute (defaults to Lax in modern browsers)"})
    elif ss == "None" and not attrs["secure"]:
        findings.append({"severity": "critical", "code": "samesite_none_insecure", "cookie": name, "message": "SameSite=None requires 'Secure' or browsers will reject the cookie"})
    elif ss == "None" and not attrs["partitioned"]:
        findings.append({"severity": "info", "code": "samesite_none_unpartitioned", "cookie": name, "message": "Consider adding 'Partitioned' (CHIPS) for third-party SameSite=None cookies"})

    if prefix == "__Host-":
        if not attrs["secure"]:
            findings.append({"severity": "critical", "code": "host_prefix_missing_secure", "cookie": name, "message": "'__Host-' prefix requires 'Secure'"})
        if attrs["domain"]:
            findings.append({"severity": "critical", "code": "host_prefix_has_domain", "cookie": name, "message": "'__Host-' prefix must NOT set 'Domain'"})
        if attrs["path"] != "/":
            findings.append({"severity": "critical", "code": "host_prefix_bad_path", "cookie": name, "message": "'__Host-' prefix requires 'Path=/'"})
    elif prefix == "__Secure-" and not attrs["secure"]:
        findings.append({"severity": "critical", "code": "secure_prefix_missing_secure", "cookie": name, "message": "'__Secure-' prefix requires 'Secure'"})

    if attrs["max_age"] is not None and attrs["max_age"] > _MAX_AGE_CAP_SECONDS:
        findings.append({"severity": "warning", "code": "max_age_exceeds_cap", "cookie": name, "message": f"Max-Age ({attrs['max_age']}s) exceeds 400-day browser cap"})

    if attrs["domain"] and "." not in attrs["domain"]:
        findings.append({"severity": "high", "code": "broad_domain", "cookie": name, "message": f"Domain '{attrs['domain']}' is overly broad"})

    if attrs["path"] is None:
        findings.append({"severity": "info", "code": "missing_path", "cookie": name, "message": "Explicit 'Path=/' is recommended to avoid implicit path scoping"})

    if request_url:
        split = urlsplit(request_url)
        if split.scheme.lower() == "http" and attrs["secure"]:
            findings.append({"severity": "warning", "code": "secure_on_http", "cookie": name, "message": "Secure cookie set over plain HTTP will be rejected"})
        if attrs["domain"] and split.hostname and not _domain_matches(split.hostname, attrs["domain"]):
            findings.append({"severity": "high", "code": "domain_mismatch", "cookie": name, "message": f"Domain '{attrs['domain']}' does not match origin host '{split.hostname}'"})

    return findings


def audit_cookies(headers: Any, request_url: str | None = None) -> dict[str, Any]:
    """Security-audit one or more Set-Cookie headers."""
    items = _as_header_list(headers)
    cookies = [_parse_single_cookie(h) for h in items]
    all_findings: list[dict[str, str]] = []
    name_counts: Counter[str] = Counter()

    for cookie in cookies:
        name_counts[cookie["name"]] += 1
        all_findings.extend(_audit_one(cookie, request_url=request_url))

    for cname, cnt in sorted(name_counts.items()):
        if cnt > 1:
            all_findings.append({"severity": "warning", "code": "duplicate_cookie_name", "cookie": cname, "message": f"Cookie '{cname}' appears {cnt} times in headers"})

    weights = {"critical": 25, "high": 15, "medium": 10, "warning": 6, "info": 2}
    penalty = sum(weights.get(f["severity"], 5) for f in all_findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"

    return {
        "cookie_count": len(cookies),
        "score": score,
        "grade": grade,
        "finding_count": len(all_findings),
        "findings": all_findings,
        "cookies": cookies,
    }


def _evaluate_send(
    cookie: dict[str, Any],
    origin_host: str,
    host_only: bool,
    effective_domain: str,
    effective_path: str,
    request_url: str,
    initiator_url: str | None,
    method: str,
    request_type: str,
) -> tuple[bool, str]:
    req_parts = urlsplit(request_url)
    req_scheme = req_parts.scheme.lower()
    req_host = (req_parts.hostname or "").lower()
    req_path = req_parts.path or "/"
    attrs = cookie["attributes"]

    if host_only:
        if req_host != origin_host:
            return False, "host_only_domain_mismatch"
    elif not _domain_matches(req_host, effective_domain):
        return False, "domain_mismatch"

    if not _path_matches(req_path, effective_path):
        return False, "path_mismatch"

    if attrs["secure"] and req_scheme != "https":
        return False, "secure_requires_https"

    effective_ss = attrs["same_site"] or "Lax"
    same_site = True if not initiator_url else _is_same_site(initiator_url, request_url)
    if same_site:
        return True, "same_site_allowed"

    if effective_ss == "None":
        if attrs["secure"]:
            return True, "cross_site_samesite_none_secure"
        return False, "samesite_none_without_secure"
    if effective_ss == "Strict":
        return False, "blocked_by_samesite_strict"
    # Lax allows safe top-level navigations only.
    if request_type == "navigate" and method.upper() in _SAFE_METHODS:
        return True, "allowed_by_samesite_lax_top_level_safe"
    return False, "blocked_by_samesite_lax"


def explain_samesite(
    set_cookie: str,
    cookie_url: str,
    request_url: str,
    initiator_url: str | None = None,
    method: str = "GET",
    request_type: str = "fetch",
) -> dict[str, Any]:
    """Explain whether a cookie would be attached to a specific request."""
    cookie = _parse_single_cookie(set_cookie)
    origin = urlsplit(cookie_url)
    origin_host = (origin.hostname or "").lower()
    domain_attr = cookie["attributes"]["domain"]
    host_only = domain_attr is None
    eff_domain = domain_attr or origin_host
    eff_path = cookie["attributes"]["path"] or _default_path(origin.path)
    sent, reason = _evaluate_send(
        cookie=cookie,
        origin_host=origin_host,
        host_only=host_only,
        effective_domain=eff_domain,
        effective_path=eff_path,
        request_url=request_url,
        initiator_url=initiator_url,
        method=method,
        request_type=request_type,
    )
    return {
        "cookie_name": cookie["name"],
        "same_site_effective": cookie["attributes"]["same_site"] or "Lax",
        "same_site_request": True if not initiator_url else _is_same_site(initiator_url, request_url),
        "would_send": sent,
        "reason": reason,
    }


def simulate_cookie_jar(
    responses: list[dict[str, Any]],
    requests: list[dict[str, Any]],
    now: str | None = None,
) -> dict[str, Any]:
    """Replay responses into an offline cookie jar and evaluate outbound requests."""
    if not isinstance(responses, list) or not isinstance(requests, list):
        raise ValueError("responses and requests must be lists")
    now_dt = _parse_datetime(now) or datetime(2026, 1, 1, tzinfo=timezone.utc)
    now_ts = now_dt.timestamp()

    jar: dict[tuple[str, str, str], dict[str, Any]] = {}
    rejected: list[dict[str, str]] = []

    for resp in responses:
        url = str(resp.get("url", ""))
        split = urlsplit(url)
        origin_host = (split.hostname or "").lower()
        origin_scheme = split.scheme.lower()
        raw_headers = resp.get("set_cookies") or []
        if isinstance(raw_headers, str):
            raw_headers = [raw_headers]
        for hdr in raw_headers:
            cookie = _parse_single_cookie(str(hdr))
            attrs = cookie["attributes"]
            if attrs["secure"] and origin_scheme != "https":
                rejected.append({"cookie": cookie["name"], "reason": "secure_set_over_http"})
                continue
            if attrs["same_site"] == "None" and not attrs["secure"]:
                rejected.append({"cookie": cookie["name"], "reason": "samesite_none_without_secure"})
                continue
            if cookie["prefix"] == "__Host-" and (not attrs["secure"] or attrs["domain"] or attrs["path"] != "/"):
                rejected.append({"cookie": cookie["name"], "reason": "invalid_host_prefix"})
                continue
            if cookie["prefix"] == "__Secure-" and not attrs["secure"]:
                rejected.append({"cookie": cookie["name"], "reason": "invalid_secure_prefix"})
                continue
            if attrs["domain"] and not _domain_matches(origin_host, attrs["domain"]):
                rejected.append({"cookie": cookie["name"], "reason": "domain_mismatch_on_set"})
                continue

            host_only = attrs["domain"] is None
            eff_domain = attrs["domain"] or origin_host
            eff_path = attrs["path"] or _default_path(split.path)
            expiry_ts: float | None = None
            if attrs["max_age"] is not None:
                expiry_ts = now_ts + min(attrs["max_age"], _MAX_AGE_CAP_SECONDS)
            elif attrs["expires_iso"] is not None:
                exp_dt = _parse_datetime(attrs["expires_iso"])
                if exp_dt is not None:
                    expiry_ts = min(exp_dt.timestamp(), now_ts + _MAX_AGE_CAP_SECONDS)

            key = (cookie["name"], eff_domain, eff_path)
            if expiry_ts is not None and expiry_ts <= now_ts:
                jar.pop(key, None)
                continue
            jar[key] = {
                "cookie": cookie,
                "origin_host": origin_host,
                "host_only": host_only,
                "domain": eff_domain,
                "path": eff_path,
                "expiry_ts": expiry_ts,
            }

    results: list[dict[str, Any]] = []
    for req in requests:
        req_url = str(req.get("url", ""))
        initiator = req.get("initiator_url")
        method = str(req.get("method", "GET")).upper()
        req_type = str(req.get("request_type", "fetch")).lower()
        sent_list: list[dict[str, str]] = []
        blocked_list: list[dict[str, str]] = []

        for entry in jar.values():
            if entry["expiry_ts"] is not None and entry["expiry_ts"] <= now_ts:
                continue
            ok, reason = _evaluate_send(
                cookie=entry["cookie"],
                origin_host=entry["origin_host"],
                host_only=entry["host_only"],
                effective_domain=entry["domain"],
                effective_path=entry["path"],
                request_url=req_url,
                initiator_url=str(initiator) if initiator else None,
                method=method,
                request_type=req_type,
            )
            if ok:
                sent_list.append({"name": entry["cookie"]["name"], "value": entry["cookie"]["value"], "reason": reason})
            else:
                blocked_list.append({"name": entry["cookie"]["name"], "reason": reason})

        cookie_header = "; ".join(f"{c['name']}={c['value']}" for c in sent_list)
        results.append({
            "url": req_url,
            "method": method,
            "request_type": req_type,
            "initiator_url": initiator,
            "cookie_header": cookie_header,
            "sent": sent_list,
            "blocked": blocked_list,
        })

    return {
        "stored_count": len(jar),
        "rejected_count": len(rejected),
        "rejected": rejected,
        "requests": results,
    }


def harden_set_cookie(
    headers: Any,
    samesite: str = "Lax",
    use_host_prefix: bool = False,
    max_age_cap: int = _MAX_AGE_CAP_SECONDS,
    http_only: bool = True,
) -> dict[str, Any]:
    """Generate hardened Set-Cookie headers and compare before/after audit scores."""
    if samesite not in ("Strict", "Lax", "None"):
        raise ValueError("samesite must be Strict, Lax, or None")
    items = _as_header_list(headers)
    before = audit_cookies(items)
    hardened_headers: list[str] = []

    for hdr in items:
        cookie = _parse_single_cookie(hdr)
        name = cookie["name"]
        value = cookie["value"]
        attrs = cookie["attributes"]
        if use_host_prefix and not name.startswith("__Host-"):
            name = name.removeprefix("__Secure-")
            name = f"__Host-{name}"

        parts = [f"{name}={value}"]
        if use_host_prefix or name.startswith("__Host-"):
            parts.append("Path=/")
        else:
            parts.append(f"Path={attrs['path'] or '/'}")
            if attrs["domain"]:
                parts.append(f"Domain={attrs['domain']}")
        parts.append("Secure")
        if http_only or attrs["http_only"]:
            parts.append("HttpOnly")
        parts.append(f"SameSite={samesite}")
        if samesite == "None":
            parts.append("Partitioned")
        if attrs["max_age"] is not None:
            capped = max(0, min(attrs["max_age"], max_age_cap))
            parts.append(f"Max-Age={capped}")
        elif attrs["expires_iso"] is not None:
            exp_dt = _parse_datetime(attrs["expires_iso"])
            if exp_dt is not None:
                parts.append(f"Expires={format_datetime(exp_dt, usegmt=True)}")
        hardened_headers.append("; ".join(parts))

    after = audit_cookies(hardened_headers)
    return {
        "before_score": before["score"],
        "before_grade": before["grade"],
        "after_score": after["score"],
        "after_grade": after["grade"],
        "hardened_headers": hardened_headers,
        "remaining_findings": after["findings"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_set_cookie":
            res = parse_set_cookie(args["headers"])
        elif tool_name == "audit_cookies":
            res = audit_cookies(args["headers"], request_url=args.get("request_url"))
        elif tool_name == "explain_samesite":
            res = explain_samesite(
                set_cookie=args["set_cookie"],
                cookie_url=args["cookie_url"],
                request_url=args["request_url"],
                initiator_url=args.get("initiator_url"),
                method=str(args.get("method", "GET")),
                request_type=str(args.get("request_type", "fetch")),
            )
        elif tool_name == "simulate_cookie_jar":
            res = simulate_cookie_jar(
                responses=args["responses"],
                requests=args["requests"],
                now=args.get("now"),
            )
        elif tool_name == "harden_set_cookie":
            res = harden_set_cookie(
                args["headers"],
                samesite=str(args.get("samesite", "Lax")),
                use_host_prefix=bool(args.get("use_host_prefix", False)),
                max_age_cap=int(args.get("max_age_cap", _MAX_AGE_CAP_SECONDS)),
                http_only=bool(args.get("http_only", True)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTTP Set-Cookie and SameSite lab")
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
