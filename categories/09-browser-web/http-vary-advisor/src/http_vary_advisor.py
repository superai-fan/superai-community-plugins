"""Offline HTTP Vary header and CDN cache-key explosion auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-http-vary-advisor"

_SAFE_HEADERS = {
    "accept-encoding": (4, "CDN usually normalizes encodings (gzip/br/zstd/identity)."),
    "origin": (6, "Keep only for dynamic CORS responses with bounded origins."),
}

_MODERATE_HEADERS = {
    "accept": (6, "Normalize Accept to a small set of media types at the edge."),
    "accept-language": (12, "Collapse Accept-Language to supported locales instead of raw header values."),
    "sec-ch-ua-mobile": (2, "Prefer Client Hint boolean over raw User-Agent."),
    "sec-ch-ua-platform": (5, "Low-entropy Client Hint; acceptable if truly needed."),
    "save-data": (2, "Binary preference hint."),
}

_HIGH_RISK_HEADERS = {
    "user-agent": (200, "Explodes cache keys; replace with device-class header or Sec-CH-UA-Mobile."),
    "cookie": (1000, "Near-per-user cache fragmentation; strip unused cookies or bypass cache for private responses."),
    "authorization": (1000, "Marks per-user auth; use Cache-Control: private or no-store instead of Vary."),
    "referer": (250, "Unbounded referrer URLs destroy cache hit rate."),
    "x-forwarded-for": (1000, "Per-client address fragments shared CDN cache completely."),
    "x-request-id": (1000, "Unique per-request identifier makes every entry uncacheable."),
    "if-none-match": (100, "Validator header should not be part of the Vary cache key."),
    "if-modified-since": (100, "Validator header should not be part of the Vary cache key."),
    "range": (50, "Byte-range requests should use CDN range caching, not Vary."),
}

_HEADER_REWRITES = {
    "user-agent": "sec-ch-ua-mobile",
    "accept-language": "x-app-locale",
    "accept": "x-media-type",
    "referer": None,
    "cookie": None,
    "authorization": None,
    "x-forwarded-for": None,
    "x-request-id": None,
    "if-none-match": None,
    "if-modified-since": None,
    "range": None,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_vary_header",
        "description": "Parse, normalize, and deduplicate one or more HTTP Vary header strings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vary": {"type": ["string", "array"]},
            },
            "required": ["vary"],
        },
    },
    {
        "name": "audit_vary_header",
        "description": "Audit HTTP Vary tokens and optional Cache-Control header for cache-key blowup and semantic conflicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vary": {"type": ["string", "array"]},
                "cache_control": {"type": "string"},
            },
            "required": ["vary"],
        },
    },
    {
        "name": "estimate_cache_key_space",
        "description": "Estimate multiplicative CDN cache-key variant count using default or custom per-header cardinalities.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vary": {"type": ["string", "array"]},
                "cardinalities": {"type": "object"},
                "max_variants": {"type": "integer"},
            },
            "required": ["vary"],
        },
    },
    {
        "name": "suggest_normalized_vary",
        "description": "Produce a normalized CDN-friendly Vary header and rewrite actions for risky tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vary": {"type": ["string", "array"]},
                "allow_origin": {"type": "boolean"},
            },
            "required": ["vary"],
        },
    },
    {
        "name": "vary_advisor_summary",
        "description": "Run combined Vary audit, cardinality estimate, and normalization recommendations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vary": {"type": ["string", "array"]},
                "cache_control": {"type": "string"},
                "cardinalities": {"type": "object"},
            },
            "required": ["vary"],
        },
    },
]


def _normalize_vary_input(vary: Any) -> tuple[list[str], list[str]]:
    raw_lines: list[str]
    if isinstance(vary, str):
        raw_lines = [vary]
    elif isinstance(vary, list) and all(isinstance(x, str) for x in vary):
        raw_lines = vary
    else:
        raise ValueError("vary must be a string or list of strings")

    tokens: list[str] = []
    duplicates: list[str] = []
    seen: set[str] = set()
    for line in raw_lines:
        for part in line.split(","):
            tok = part.strip().lower()
            if not tok:
                continue
            if tok in seen:
                duplicates.append(tok)
                continue
            seen.add(tok)
            tokens.append(tok)
    return tokens, duplicates


def _parse_cache_control(cc: str) -> set[str]:
    directives: set[str] = set()
    for part in cc.split(","):
        item = part.strip().lower()
        if not item:
            continue
        key = item.split("=", 1)[0].strip()
        directives.add(key)
    return directives


def _parse_vary_header(args: dict[str, Any]) -> dict[str, Any]:
    tokens, duplicates = _normalize_vary_input(args.get("vary"))
    return {
        "token_count": len(tokens),
        "tokens": tokens,
        "duplicates": duplicates,
        "has_wildcard": "*" in tokens,
        "canonical_header": ", ".join(sorted(tokens)),
    }


def _audit_vary_header(args: dict[str, Any]) -> dict[str, Any]:
    tokens, duplicates = _normalize_vary_input(args.get("vary"))
    cc_raw = args.get("cache_control", "")
    if not isinstance(cc_raw, str):
        raise ValueError("cache_control must be a string")
    cc_dirs = _parse_cache_control(cc_raw)

    findings: list[dict[str, Any]] = []
    penalty = 0

    if duplicates:
        findings.append(
            {
                "code": "duplicate_vary_tokens",
                "severity": "low",
                "tokens": duplicates,
                "message": f"Duplicate Vary token(s) detected: {', '.join(duplicates)}.",
            }
        )
        penalty += 4

    if "*" in tokens:
        findings.append(
            {
                "code": "vary_wildcard",
                "severity": "high",
                "message": "Vary: * prevents shared CDN caching for all requests.",
            }
        )
        penalty += 40
        if len(tokens) > 1:
            findings.append(
                {
                    "code": "wildcard_combined_with_tokens",
                    "severity": "medium",
                    "message": "Vary: * makes additional header tokens redundant.",
                }
            )
            penalty += 8
        if cc_dirs & {"public", "s-maxage"}:
            findings.append(
                {
                    "code": "public_cache_with_vary_wildcard",
                    "severity": "high",
                    "message": "Cache-Control advertises shared caching while Vary: * disables it.",
                }
            )
            penalty += 15

    for tok in tokens:
        if tok == "*":
            continue
        if tok in _HIGH_RISK_HEADERS:
            _, note = _HIGH_RISK_HEADERS[tok]
            findings.append(
                {
                    "code": "high_cardinality_vary",
                    "severity": "high",
                    "header": tok,
                    "message": f"Vary: {tok} causes severe cache fragmentation. {note}",
                }
            )
            penalty += 22
            if tok in {"cookie", "authorization"} and ("public" in cc_dirs or "s-maxage" in cc_dirs):
                findings.append(
                    {
                        "code": "shared_cache_with_private_vary",
                        "severity": "high",
                        "header": tok,
                        "message": f"Shared cache directive paired with Vary: {tok} risks poor hit rate or leakage.",
                    }
                )
                penalty += 12
        elif tok in _MODERATE_HEADERS:
            _, note = _MODERATE_HEADERS[tok]
            findings.append(
                {
                    "code": "moderate_cardinality_vary",
                    "severity": "medium",
                    "header": tok,
                    "message": f"Vary: {tok} multiplies cache variants. {note}",
                }
            )
            penalty += 8
        elif tok not in _SAFE_HEADERS:
            findings.append(
                {
                    "code": "custom_vary_header",
                    "severity": "info",
                    "header": tok,
                    "message": f"Custom Vary header '{tok}'; confirm bounded cardinality at the edge.",
                }
            )
            penalty += 3

    if len(tokens) > 3 and "*" not in tokens:
        findings.append(
            {
                "code": "too_many_vary_headers",
                "severity": "medium",
                "message": f"{len(tokens)} Vary headers create multiplicative cache-key growth.",
            }
        )
        penalty += 10

    score = max(0, 100 - penalty)
    return {
        "tokens": tokens,
        "score": score,
        "cacheability": "uncacheable" if "*" in tokens else ("poor" if score < 60 else ("fair" if score < 85 else "good")),
        "finding_count": len(findings),
        "findings": findings,
    }


def _estimate_cache_key_space(args: dict[str, Any]) -> dict[str, Any]:
    tokens, _ = _normalize_vary_input(args.get("vary"))
    custom_cards = args.get("cardinalities") or {}
    if not isinstance(custom_cards, dict):
        raise ValueError("cardinalities must be an object")
    max_variants = args.get("max_variants", 32)
    if not isinstance(max_variants, int) or max_variants <= 0:
        raise ValueError("max_variants must be a positive integer")

    if "*" in tokens:
        return {
            "tokens": tokens,
            "unbounded": True,
            "estimated_variants": None,
            "max_variants": max_variants,
            "risk": "critical",
            "breakdown": [{"header": "*", "estimated_cardinality": "unbounded"}],
        }

    norm_custom = {str(k).strip().lower(): v for k, v in custom_cards.items()}
    breakdown: list[dict[str, Any]] = []
    variants = 1
    for tok in tokens:
        if tok in norm_custom:
            val = norm_custom[tok]
            if not isinstance(val, int) or val <= 0:
                raise ValueError(f"cardinality for '{tok}' must be a positive integer")
            card = val
        elif tok in _SAFE_HEADERS:
            card = _SAFE_HEADERS[tok][0]
        elif tok in _MODERATE_HEADERS:
            card = _MODERATE_HEADERS[tok][0]
        elif tok in _HIGH_RISK_HEADERS:
            card = _HIGH_RISK_HEADERS[tok][0]
        else:
            card = 10
        variants *= card
        breakdown.append({"header": tok, "estimated_cardinality": card})

    if variants <= max_variants:
        risk = "low"
    elif variants <= max_variants * 4:
        risk = "medium"
    elif variants <= max_variants * 20:
        risk = "high"
    else:
        risk = "critical"

    return {
        "tokens": tokens,
        "unbounded": False,
        "estimated_variants": variants,
        "max_variants": max_variants,
        "exceeds_budget": variants > max_variants,
        "risk": risk,
        "breakdown": breakdown,
    }


def _suggest_normalized_vary(args: dict[str, Any]) -> dict[str, Any]:
    tokens, _ = _normalize_vary_input(args.get("vary"))
    allow_origin = bool(args.get("allow_origin", True))
    keep: list[str] = []
    actions: list[dict[str, Any]] = []

    for tok in tokens:
        if tok == "*":
            actions.append({"header": "*", "action": "remove", "reason": "Replace wildcard with explicit low-cardinality headers or Cache-Control: private."})
            continue
        if tok == "origin" and not allow_origin:
            actions.append({"header": "origin", "action": "remove", "reason": "Drop Origin from Vary when serving non-CORS static assets."})
            continue
        if tok in _SAFE_HEADERS:
            keep.append(tok)
            actions.append({"header": tok, "action": "keep", "reason": _SAFE_HEADERS[tok][1]})
            continue
        if tok in _HEADER_REWRITES:
            replacement = _HEADER_REWRITES[tok]
            if replacement:
                if replacement not in keep:
                    keep.append(replacement)
                actions.append({"header": tok, "action": "replace", "replacement": replacement, "reason": f"Normalize '{tok}' to bounded edge header '{replacement}'."})
            else:
                actions.append({"header": tok, "action": "drop", "reason": f"Remove '{tok}' from Vary to prevent CDN cache fragmentation."})
            continue
        keep.append(tok)
        actions.append({"header": tok, "action": "review", "reason": "Confirm bounded values before keeping in Vary."})

    normalized = sorted(set(keep))
    return {
        "original_header": ", ".join(tokens),
        "suggested_header": ", ".join(normalized),
        "suggested_tokens": normalized,
        "actions": actions,
    }


def _vary_advisor_summary(args: dict[str, Any]) -> dict[str, Any]:
    audit = _audit_vary_header(args)
    key_space = _estimate_cache_key_space(args)
    normalized = _suggest_normalized_vary(args)
    recommendations: list[str] = []
    codes = {f["code"] for f in audit["findings"]}
    if "vary_wildcard" in codes:
        recommendations.append("Remove Vary: * on cacheable routes; use explicit Cache-Control: private if personalized.")
    if "high_cardinality_vary" in codes:
        recommendations.append("Replace high-cardinality headers (User-Agent/Cookie/Authorization/Referer) at the edge.")
    if key_space.get("unbounded") or key_space.get("exceeds_budget"):
        recommendations.append("Reduce combined Vary cardinality so cache variants stay within CDN memory bounds.")
    if normalized["suggested_header"] != normalized["original_header"]:
        recommendations.append(f"Adopt normalized header: Vary: {normalized['suggested_header'] or '<omit>'}")

    return {
        "cacheability": audit["cacheability"],
        "key_space_risk": key_space["risk"],
        "audit": audit,
        "key_space": key_space,
        "normalization": normalized,
        "recommendations": recommendations,
    }


_HANDLERS = {
    "parse_vary_header": _parse_vary_header,
    "audit_vary_header": _audit_vary_header,
    "estimate_cache_key_space": _estimate_cache_key_space,
    "suggest_normalized_vary": _suggest_normalized_vary,
    "vary_advisor_summary": _vary_advisor_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline HTTP Vary header and CDN cache-key auditor.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
