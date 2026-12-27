"""Universal Link, App Link & Scheme Auditor - stdlib only.

Audits Apple AASA universal links, Android assetlinks.json statements, and
mobile route tables for wildcard collisions, shadowed patterns, fallback gaps,
and open-redirect query parameters.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-deeplink-route-qa"

_APPID_PATTERN = r"^[A-Z0-9]{10}\.[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$"
_PKG_PATTERN = r"^[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z][a-zA-Z0-9_]*)+$"
_SHA256_FP_PATTERN = r"^(?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}$"
_OPEN_REDIRECT_PARAMS = {"next", "redirect", "redirect_url", "redirect_uri", "return", "return_to", "target", "url", "goto", "dest"}
_VALID_HANDLE_URLS = "delegate_permission/common.handle_all_urls"
_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_aasa_config",
        "description": "Validate an Apple apple-app-site-association (AASA) applinks JSON document for appID syntax and path/wildcard issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "aasa": {"type": "object", "description": "Parsed AASA JSON dictionary."},
            },
            "required": ["aasa"],
        },
    },
    {
        "name": "audit_assetlinks",
        "description": "Validate Android Digital Asset Links (assetlinks.json) statements, relations, package names, and SHA-256 cert fingerprints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "statements": {"type": "array", "description": "Parsed assetlinks.json statement list."},
            },
            "required": ["statements"],
        },
    },
    {
        "name": "audit_route_table",
        "description": "Audit mobile deep-link route tables for wildcard collisions, shadowed rules, fallback gaps, scheme risks, and open-redirect params.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "description": "List of {pattern, screen, scheme, fallback_url, allow_params, redirect_allowlist} routes."},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "match_deeplink_url",
        "description": "Simulate matching a deep-link URL against a route table and report matched screen, params, and open-redirect warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Candidate deep-link URL to test."},
                "routes": {"type": "array", "description": "Route table entries."},
            },
            "required": ["url", "routes"],
        },
    },
]


def audit_aasa_config(aasa: dict[str, Any]) -> dict[str, Any]:
    """Validate Apple AASA applinks structure, appID format, and path rules."""
    if not isinstance(aasa, dict):
        return {"valid": False, "detail_count": 0, "findings": [{"rule_id": "DLQ-AASA-000", "severity": "HIGH", "message": "AASA must be a JSON object."}]}

    findings: list[dict[str, str]] = []
    applinks = aasa.get("applinks")
    if not isinstance(applinks, dict):
        findings.append({"rule_id": "DLQ-AASA-001", "severity": "HIGH", "message": "Missing top-level 'applinks' object."})
        return {"valid": False, "detail_count": 0, "findings": findings}

    details = applinks.get("details")
    if not isinstance(details, list) or not details:
        findings.append({"rule_id": "DLQ-AASA-002", "severity": "HIGH", "message": "applinks.details must be a non-empty list."})
        return {"valid": False, "detail_count": 0, "findings": findings}

    seen_appids: set[str] = set()
    for idx, entry in enumerate(details):
        if not isinstance(entry, dict):
            findings.append({"rule_id": "DLQ-AASA-003", "severity": "HIGH", "message": f"details[{idx}] must be an object."})
            continue
        app_ids = entry.get("appIDs") or ([entry["appID"]] if entry.get("appID") else [])
        if not app_ids:
            findings.append({"rule_id": "DLQ-AASA-004", "severity": "HIGH", "message": f"details[{idx}] omits appID/appIDs."})
        for aid in app_ids:
            aid_s = str(aid).strip()
            if not re.match(_APPID_PATTERN, aid_s):
                findings.append({"rule_id": "DLQ-AASA-005", "severity": "HIGH", "message": f"Invalid Apple appID format '{aid_s}'."})
            if aid_s in seen_appids:
                findings.append({"rule_id": "DLQ-AASA-006", "severity": "MEDIUM", "message": f"Duplicate appID '{aid_s}' across details blocks."})
            seen_appids.add(aid_s)

        paths = entry.get("paths")
        components = entry.get("components")
        if paths is None and components is None:
            findings.append({"rule_id": "DLQ-AASA-007", "severity": "HIGH", "message": f"details[{idx}] needs 'components' or legacy 'paths'."})

        if isinstance(paths, list):
            seen_wildcard = False
            for p in paths:
                ps = str(p)
                if ps == "*":
                    seen_wildcard = True
                    findings.append({"rule_id": "DLQ-AASA-008", "severity": "MEDIUM", "message": f"details[{idx}] uses broad catch-all '*' path."})
                elif ps.startswith("NOT ") and seen_wildcard:
                    findings.append({"rule_id": "DLQ-AASA-009", "severity": "HIGH", "message": f"Exclusion '{ps}' placed after catch-all '*' will never apply."})
        if isinstance(components, list):
            for c_idx, comp in enumerate(components):
                if not isinstance(comp, dict) or not any(k in comp for k in ("/", "?", "#")):
                    findings.append({"rule_id": "DLQ-AASA-010", "severity": "MEDIUM", "message": f"details[{idx}].components[{c_idx}] omits '/', '?', or '#' matcher."})

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "valid": high_count == 0,
        "detail_count": len(details),
        "app_id_count": len(seen_appids),
        "findings": findings,
    }


def audit_assetlinks(statements: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate Android Digital Asset Links JSON statements."""
    if not isinstance(statements, list) or not statements:
        return {"valid": False, "statement_count": 0, "findings": [{"rule_id": "DLQ-AND-000", "severity": "HIGH", "message": "assetlinks statements must be a non-empty list."}]}

    findings: list[dict[str, str]] = []
    seen_pkgs: set[str] = set()
    for idx, stmt in enumerate(statements):
        if not isinstance(stmt, dict):
            findings.append({"rule_id": "DLQ-AND-001", "severity": "HIGH", "message": f"statements[{idx}] must be an object."})
            continue
        rels = stmt.get("relation")
        if not isinstance(rels, list) or not rels:
            findings.append({"rule_id": "DLQ-AND-002", "severity": "HIGH", "message": f"statements[{idx}] missing relation list."})
        elif _VALID_HANDLE_URLS not in rels:
            findings.append({"rule_id": "DLQ-AND-003", "severity": "MEDIUM", "message": f"statements[{idx}] omits '{_VALID_HANDLE_URLS}'."})

        target = stmt.get("target")
        if not isinstance(target, dict):
            findings.append({"rule_id": "DLQ-AND-004", "severity": "HIGH", "message": f"statements[{idx}] missing target object."})
            continue
        if target.get("namespace") != "android_app":
            findings.append({"rule_id": "DLQ-AND-005", "severity": "HIGH", "message": f"statements[{idx}] namespace must be 'android_app'."})
        pkg = str(target.get("package_name") or "").strip()
        if not re.match(_PKG_PATTERN, pkg):
            findings.append({"rule_id": "DLQ-AND-006", "severity": "HIGH", "message": f"statements[{idx}] invalid Android package_name '{pkg}'."})
        elif pkg in seen_pkgs:
            findings.append({"rule_id": "DLQ-AND-007", "severity": "LOW", "message": f"Duplicate package_name '{pkg}' in assetlinks."})
        seen_pkgs.add(pkg)

        fps = target.get("sha256_cert_fingerprints")
        if not isinstance(fps, list) or not fps:
            findings.append({"rule_id": "DLQ-AND-008", "severity": "HIGH", "message": f"statements[{idx}] missing sha256_cert_fingerprints."})
        else:
            for fp in fps:
                if not re.match(_SHA256_FP_PATTERN, str(fp).strip()):
                    findings.append({"rule_id": "DLQ-AND-009", "severity": "HIGH", "message": f"Invalid SHA-256 cert fingerprint '{fp}'."})

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "valid": high_count == 0,
        "statement_count": len(statements),
        "packages": sorted(seen_pkgs),
        "findings": findings,
    }


def _pattern_segments(pattern: str) -> list[str]:
    clean = str(pattern or "").strip().split("?", 1)[0].split("#", 1)[0]
    return [seg for seg in clean.strip("/").split("/") if seg]


def _pattern_specificity(pattern: str) -> tuple[int, int]:
    segs = _pattern_segments(pattern)
    if any(s == "*" or s.startswith("**") for s in segs):
        return (0, len(segs))
    static = sum(1 for s in segs if not s.startswith(":"))
    return (1 + static, len(segs))


def _patterns_collide(pat_a: str, pat_b: str) -> str | None:
    sa = _pattern_segments(pat_a)
    sb = _pattern_segments(pat_b)
    if sa == sb:
        return "exact_duplicate"
    if len(sa) == len(sb):
        all_match = True
        for a, b in zip(sa, sb):
            a_dyn = a.startswith(":") or a == "*"
            b_dyn = b.startswith(":") or b == "*"
            if a != b and not (a_dyn or b_dyn):
                all_match = False
                break
        if all_match:
            return "parameter_overlap"
    # Wildcard shadowing check
    for idx in range(min(len(sa), len(sb))):
        if sa[idx] in ("*", "**") or sb[idx] in ("*", "**"):
            return "wildcard_shadow"
        a_dyn = sa[idx].startswith(":")
        b_dyn = sb[idx].startswith(":")
        if sa[idx] != sb[idx] and not (a_dyn or b_dyn):
            return None
    return None


def audit_route_table(routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit mobile deep-link route tables for collisions, fallbacks, and open redirects."""
    if not isinstance(routes, list) or not routes:
        return {"passed": False, "route_count": 0, "findings": [{"rule_id": "DLQ-RT-000", "severity": "HIGH", "message": "routes must be a non-empty list."}]}

    findings: list[dict[str, str]] = []
    collisions: list[dict[str, str]] = []

    for idx, route in enumerate(routes):
        if not isinstance(route, dict):
            findings.append({"rule_id": "DLQ-RT-001", "severity": "HIGH", "message": f"routes[{idx}] must be an object."})
            continue
        pat = str(route.get("pattern") or "").strip()
        screen = str(route.get("screen") or "").strip()
        scheme = str(route.get("scheme") or "https").strip().lower()
        fallback = str(route.get("fallback_url") or "").strip()
        allow_params = [str(p).lower() for p in (route.get("allow_params") or [])]

        if not pat.startswith("/"):
            findings.append({"rule_id": "DLQ-RT-002", "severity": "HIGH", "message": f"Route '{pat}' must start with '/'."})
        if not screen:
            findings.append({"rule_id": "DLQ-RT-003", "severity": "HIGH", "message": f"Route '{pat}' omits target screen."})
        if not fallback:
            findings.append({"rule_id": "DLQ-RT-004", "severity": "MEDIUM", "message": f"Route '{pat}' omits fallback_url for web/uninstalled users."})
        elif fallback.startswith("http://"):
            findings.append({"rule_id": "DLQ-RT-005", "severity": "HIGH", "message": f"Route '{pat}' fallback_url uses insecure HTTP."})

        if scheme != "https":
            findings.append({"rule_id": "DLQ-RT-006", "severity": "MEDIUM", "message": f"Route '{pat}' relies on custom scheme '{scheme}://' which is vulnerable to app hijacking."})

        risky_params = [p for p in allow_params if p in _OPEN_REDIRECT_PARAMS]
        if risky_params and not route.get("redirect_allowlist"):
            findings.append({"rule_id": "DLQ-RT-007", "severity": "HIGH", "message": f"Route '{pat}' allows redirect param(s) {risky_params} without redirect_allowlist."})

    for i in range(len(routes)):
        ri = routes[i]
        if not isinstance(ri, dict):
            continue
        pi = str(ri.get("pattern") or "")
        si = str(ri.get("scheme") or "https").lower()
        for j in range(i + 1, len(routes)):
            rj = routes[j]
            if not isinstance(rj, dict):
                continue
            pj = str(rj.get("pattern") or "")
            sj = str(rj.get("scheme") or "https").lower()
            if si != sj:
                continue
            ctype = _patterns_collide(pi, pj)
            if ctype:
                collisions.append({"pattern_a": pi, "pattern_b": pj, "type": ctype})
                sev = "HIGH" if ctype == "exact_duplicate" else "MEDIUM"
                findings.append({"rule_id": "DLQ-RT-008", "severity": sev, "message": f"Route collision ({ctype}) between '{pi}' and '{pj}'."})

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_sev = 0
    for f in findings:
        counts[f["severity"]] += 1
        max_sev = max(max_sev, _SEVERITY_RANK[f["severity"]])

    return {
        "passed": max_sev < _SEVERITY_RANK["HIGH"],
        "route_count": len(routes),
        "collision_count": len(collisions),
        "collisions": collisions,
        "counts": counts,
        "findings": findings,
    }


def _split_url_simple(url_text: str) -> tuple[str, str, dict[str, str]]:
    text = str(url_text or "").strip()
    scheme = ""
    rest = text
    if "://" in text:
        scheme, rest = text.split("://", 1)
        scheme = scheme.lower()
        if "/" in rest:
            _, path_q = rest.split("/", 1)
            path_q = "/" + path_q
        else:
            path_q = "/"
    else:
        path_q = rest if rest.startswith("/") else "/" + rest

    path_q = path_q.split("#", 1)[0]
    if "?" in path_q:
        path_part, q_part = path_q.split("?", 1)
    else:
        path_part, q_part = path_q, ""

    params: dict[str, str] = {}
    for pair in q_part.split("&"):
        if not pair:
            continue
        if "=" in pair:
            k, v = pair.split("=", 1)
            params[k] = v
        else:
            params[pair] = ""
    return scheme, path_part, params


def _match_segments(pattern: str, path: str) -> tuple[bool, dict[str, str]]:
    p_segs = _pattern_segments(pattern)
    u_segs = _pattern_segments(path)
    captured: dict[str, str] = {}
    for idx, ps in enumerate(p_segs):
        if ps in ("*", "**"):
            captured["wildcard"] = "/".join(u_segs[idx:])
            return True, captured
        if idx >= len(u_segs):
            return False, {}
        if ps.startswith(":"):
            captured[ps[1:]] = u_segs[idx]
        elif ps != u_segs[idx]:
            return False, {}
    if len(p_segs) != len(u_segs):
        return False, {}
    return True, captured


def match_deeplink_url(url: str, routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Match a candidate deep-link URL against a route table."""
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")

    scheme, path, query = _split_url_simple(url)
    ordered = sorted(routes, key=lambda r: _pattern_specificity(str(r.get("pattern") or "")), reverse=True)
    matched: dict[str, Any] | None = None
    captured: dict[str, str] = {}

    for r in ordered:
        r_scheme = str(r.get("scheme") or "https").lower()
        if scheme and r_scheme != scheme:
            continue
        ok, cap = _match_segments(str(r.get("pattern") or ""), path)
        if ok:
            matched = r
            captured = cap
            break

    redirect_warnings: list[str] = []
    for qk, qv in query.items():
        if qk.lower() in _OPEN_REDIRECT_PARAMS and ("://" in qv or qv.startswith("//")):
            redirect_warnings.append(f"Query parameter '{qk}' carries external-style redirect target '{qv}'.")

    if matched is None:
        return {
            "matched": False,
            "scheme": scheme,
            "path": path,
            "screen": "",
            "params": {},
            "query": query,
            "fallback_url": "",
            "redirect_warnings": redirect_warnings,
        }

    return {
        "matched": True,
        "scheme": scheme,
        "path": path,
        "pattern": str(matched.get("pattern") or ""),
        "screen": str(matched.get("screen") or ""),
        "params": captured,
        "query": query,
        "fallback_url": str(matched.get("fallback_url") or ""),
        "redirect_warnings": redirect_warnings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_aasa_config":
        return audit_aasa_config(aasa=args["aasa"])
    if name == "audit_assetlinks":
        return audit_assetlinks(statements=args["statements"])
    if name == "audit_route_table":
        return audit_route_table(routes=args["routes"])
    if name == "match_deeplink_url":
        return match_deeplink_url(url=args["url"], routes=args["routes"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Universal Link, App Link & Scheme Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
