"""HTTP Cache-Control & CDN Header Planner - stdlib only.

Parses and audits Cache-Control, ETag, Vary, and stale-while-revalidate headers
across routes; flags private-data cache leaks and conflicts; emits route header
presets; and estimates edge cache hit ratios.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-edge-cache-policy"

_BOOL_DIRECTIVES = {
    "public",
    "private",
    "no-cache",
    "no-store",
    "no-transform",
    "must-revalidate",
    "proxy-revalidate",
    "immutable",
    "must-understand",
}
_INT_DIRECTIVES = {
    "max-age",
    "s-maxage",
    "stale-while-revalidate",
    "stale-if-error",
    "max-stale",
    "min-fresh",
}

PRESETS: dict[str, dict[str, Any]] = {
    "hashed_static": {
        "Cache-Control": "public, max-age=31536000, immutable",
        "Vary": "Accept-Encoding",
        "etag_mode": "strong",
        "notes": "Use strictly for content-hashed JS/CSS/font/image artifacts.",
    },
    "html_doc": {
        "Cache-Control": "public, max-age=0, s-maxage=300, stale-while-revalidate=600, must-revalidate",
        "Vary": "Accept-Encoding",
        "etag_mode": "weak",
        "notes": "Fast edge serving with immediate browser revalidation for shell HTML.",
    },
    "public_api": {
        "Cache-Control": "public, max-age=30, s-maxage=120, stale-while-revalidate=300, stale-if-error=600",
        "Vary": "Accept-Encoding, Accept-Language",
        "etag_mode": "weak",
        "notes": "Non-personalized read endpoints safe for shared edge caching.",
    },
    "private_api": {
        "Cache-Control": "private, no-store, max-age=0",
        "Vary": "Authorization",
        "etag_mode": "none",
        "notes": "User-specific or sensitive API responses must never enter shared caches.",
    },
    "media": {
        "Cache-Control": "public, max-age=86400, s-maxage=604800, stale-while-revalidate=3600",
        "Vary": "Accept-Encoding",
        "etag_mode": "strong",
        "notes": "Long-lived media assets without unique content hashes.",
    },
}

_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_cache_control",
        "description": "Parse an HTTP Cache-Control header into structured directives, numeric TTL values, and syntax warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string", "description": "Raw Cache-Control header value."},
            },
            "required": ["header"],
        },
    },
    {
        "name": "audit_route_cache_headers",
        "description": "Audit route cache policies for private-data shared-cache leaks, directive conflicts, ETag, and Vary hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "description": "List of {path, cache_control, vary, has_etag, sets_cookie, personalized, uses_auth, hashed_asset} dicts."},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "generate_cache_preset",
        "description": "Generate recommended Cache-Control, Vary, and ETag presets for standard route archetypes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "route_type": {"type": "string", "enum": list(PRESETS.keys()), "description": "Route archetype."},
                "max_age_override": {"type": "integer", "description": "Optional browser max-age override in seconds."},
                "s_maxage_override": {"type": "integer", "description": "Optional shared edge s-maxage override in seconds."},
            },
            "required": ["route_type"],
        },
    },
    {
        "name": "estimate_edge_hit_ratio",
        "description": "Estimate weighted edge cache hit ratio and origin RPS reduction for a route traffic mix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "description": "List of {path, traffic_pct, cache_control, avg_rps, avg_bytes} dicts."},
                "avg_obj_reuse_rate": {"type": "number", "description": "Baseline object reuse factor 0.1..0.99 (default 0.85)."},
            },
            "required": ["routes"],
        },
    },
]


def parse_cache_control(header: str) -> dict[str, Any]:
    """Parse an HTTP Cache-Control header into structured directives."""
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    raw = header.strip()
    directives: dict[str, Any] = {}
    warnings: list[str] = []

    if not raw:
        return {"raw": "", "directives": {}, "effective_edge_ttl": 0, "effective_browser_ttl": 0, "warnings": ["Empty Cache-Control header."]}

    for token in raw.split(","):
        part = token.strip()
        if not part:
            continue
        if "=" in part:
            k_raw, v_raw = part.split("=", 1)
            key = k_raw.strip().lower()
            val_s = v_raw.strip().strip('"')
            if key in _INT_DIRECTIVES:
                if val_s.isdigit():
                    directives[key] = int(val_s)
                else:
                    warnings.append(f"Directive '{key}' expects non-negative integer seconds (got '{val_s}').")
            else:
                directives[key] = val_s
                if key not in _BOOL_DIRECTIVES:
                    warnings.append(f"Unrecognized directive '{key}'.")
        else:
            key = part.lower()
            if key in _INT_DIRECTIVES:
                warnings.append(f"Directive '{key}' expects an integer value.")
            elif key not in _BOOL_DIRECTIVES:
                warnings.append(f"Unrecognized directive '{key}'.")
            directives[key] = True

    no_store = bool(directives.get("no-store"))
    private = bool(directives.get("private"))
    browser_ttl = 0 if no_store else int(directives.get("max-age", 0) or 0)
    if no_store or private:
        edge_ttl = 0
    elif "s-maxage" in directives and isinstance(directives["s-maxage"], int):
        edge_ttl = directives["s-maxage"]
    else:
        edge_ttl = browser_ttl

    return {
        "raw": raw,
        "directives": directives,
        "effective_browser_ttl": browser_ttl,
        "effective_edge_ttl": edge_ttl,
        "warnings": warnings,
    }


def audit_route_cache_headers(routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit HTTP cache headers across routes for leaks, conflicts, and Vary hygiene."""
    if not isinstance(routes, list) or not routes:
        return {"passed": False, "route_count": 0, "findings": [{"rule_id": "ECP-000", "severity": "HIGH", "path": "", "message": "routes must be a non-empty list."}]}

    findings: list[dict[str, str]] = []

    def _add(rule_id: str, severity: str, path: str, message: str) -> None:
        findings.append({"rule_id": rule_id, "severity": severity, "path": path, "message": message})

    for idx, route in enumerate(routes):
        if not isinstance(route, dict):
            _add("ECP-001", "HIGH", f"routes[{idx}]", "Route entry must be an object.")
            continue
        path = str(route.get("path") or f"/route-{idx + 1}").strip()
        cc_raw = str(route.get("cache_control") or "").strip()
        parsed = parse_cache_control(cc_raw)
        d = parsed["directives"]
        for w in parsed["warnings"]:
            _add("ECP-002", "LOW", path, w)

        if d.get("public") and d.get("private"):
            _add("ECP-003", "HIGH", path, "Contradictory directives: both 'public' and 'private' set.")
        if d.get("no-store") and parsed["effective_browser_ttl"] > 0:
            _add("ECP-004", "MEDIUM", path, "no-store paired with positive max-age is redundant/confusing.")
        if d.get("no-store") and d.get("immutable"):
            _add("ECP-005", "HIGH", path, "Contradictory directives: 'no-store' paired with 'immutable'.")

        is_shared_cached = (not d.get("no-store")) and (
            bool(d.get("public")) or ((not d.get("private")) and parsed["effective_edge_ttl"] > 0)
        )
        if route.get("sets_cookie") and is_shared_cached:
            _add("ECP-006", "HIGH", path, "Response sets cookies while allowing shared edge caching (session leak risk).")
        if (route.get("personalized") or route.get("uses_auth")) and is_shared_cached:
            _add("ECP-007", "HIGH", path, "Authenticated/personalized response is cacheable at shared edge without private/no-store.")

        if d.get("immutable") and not route.get("hashed_asset", False):
            _add("ECP-008", "MEDIUM", path, "'immutable' applied to non-hashed route; deployments may serve stale content.")

        vary_raw = str(route.get("vary") or "").strip()
        vary_tokens = [v.strip().lower() for v in vary_raw.split(",") if v.strip()]
        if "*" in vary_tokens:
            _add("ECP-009", "MEDIUM", path, "Vary: * effectively disables shared caching across clients.")
        elif is_shared_cached and "accept-encoding" not in vary_tokens:
            _add("ECP-010", "LOW", path, "Shared cacheable route omits 'Accept-Encoding' in Vary header.")

        if parsed["effective_edge_ttl"] > 0 and not route.get("has_etag", False):
            _add("ECP-011", "LOW", path, "Cacheable route omits ETag; conditional 304 revalidation is unavailable.")

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_sev = 0
    for f in findings:
        counts[f["severity"]] += 1
        max_sev = max(max_sev, _SEVERITY_RANK[f["severity"]])

    return {
        "passed": max_sev < _SEVERITY_RANK["HIGH"],
        "route_count": len(routes),
        "counts": counts,
        "findings": findings,
    }


def generate_cache_preset(
    route_type: str,
    max_age_override: int | None = None,
    s_maxage_override: int | None = None,
) -> dict[str, Any]:
    """Return recommended Cache-Control, Vary, and ETag configuration for a route type."""
    rtype = str(route_type or "").strip().lower()
    if rtype not in PRESETS:
        raise ValueError(f"Unsupported route_type '{rtype}' (expected one of {', '.join(PRESETS)})")
    base = dict(PRESETS[rtype])
    parsed = parse_cache_control(base["Cache-Control"])
    dirs = dict(parsed["directives"])

    if max_age_override is not None:
        dirs["max-age"] = max(0, int(max_age_override))
    if s_maxage_override is not None and rtype != "private_api":
        dirs["s-maxage"] = max(0, int(s_maxage_override))

    tokens: list[str] = []
    for k, v in dirs.items():
        if v is True:
            tokens.append(k)
        else:
            tokens.append(f"{k}={v}")
    cc_header = ", ".join(tokens)

    return {
        "route_type": rtype,
        "headers": {
            "Cache-Control": cc_header,
            "Vary": base["Vary"],
        },
        "etag_mode": base["etag_mode"],
        "notes": base["notes"],
    }


def _ttl_hit_probability(edge_ttl: int, reuse_rate: float) -> float:
    if edge_ttl <= 0:
        return 0.0
    if edge_ttl >= 86400:
        return min(0.99, reuse_rate + 0.12)
    if edge_ttl >= 3600:
        return min(0.96, reuse_rate + 0.07)
    if edge_ttl >= 300:
        return reuse_rate
    if edge_ttl >= 60:
        return reuse_rate * 0.78
    return reuse_rate * 0.45


def estimate_edge_hit_ratio(
    routes: list[dict[str, Any]],
    avg_obj_reuse_rate: float = 0.85,
) -> dict[str, Any]:
    """Estimate overall edge cache hit ratio and origin offload across routes."""
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")
    reuse = max(0.1, min(0.99, float(avg_obj_reuse_rate)))

    total_weight = 0.0
    weighted_hits = 0.0
    breakdown: list[dict[str, Any]] = []

    for idx, r in enumerate(routes):
        if not isinstance(r, dict):
            continue
        path = str(r.get("path") or f"/route-{idx + 1}")
        weight = max(0.0, float(r.get("traffic_pct", 1.0)))
        parsed = parse_cache_control(str(r.get("cache_control") or ""))
        hit_p = _ttl_hit_probability(parsed["effective_edge_ttl"], reuse)
        total_weight += weight
        weighted_hits += weight * hit_p
        breakdown.append(
            {
                "path": path,
                "traffic_pct": weight,
                "effective_edge_ttl": parsed["effective_edge_ttl"],
                "estimated_hit_ratio": round(hit_p, 4),
            }
        )

    overall_hit = (weighted_hits / total_weight) if total_weight > 0 else 0.0
    return {
        "route_count": len(breakdown),
        "estimated_hit_ratio": round(overall_hit, 4),
        "estimated_hit_pct": round(overall_hit * 100.0, 2),
        "origin_miss_pct": round((1.0 - overall_hit) * 100.0, 2),
        "breakdown": breakdown,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "parse_cache_control":
        return parse_cache_control(header=args["header"])
    if name == "audit_route_cache_headers":
        return audit_route_cache_headers(routes=args["routes"])
    if name == "generate_cache_preset":
        return generate_cache_preset(
            route_type=args["route_type"],
            max_age_override=args.get("max_age_override"),
            s_maxage_override=args.get("s_maxage_override"),
        )
    if name == "estimate_edge_hit_ratio":
        return estimate_edge_hit_ratio(
            routes=args["routes"],
            avg_obj_reuse_rate=args.get("avg_obj_reuse_rate", 0.85),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HTTP Cache-Control & CDN Header Planner CLI")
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
