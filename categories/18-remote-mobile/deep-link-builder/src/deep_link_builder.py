"""UTM, Campaign & App Deep-Link Studio - stdlib only.

Builds canonical campaign and app deep-link URLs with normalized UTM tags,
audits query length/charset/PII hygiene, detects collisions across campaign
batches, and strips tracking parameters using pure string parsing.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-deep-link-builder"

DEFAULT_MAX_URL_LENGTH = 2000
_UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content")
_TRACKING_KEYS = set(_UTM_KEYS) | {"fbclid", "gclid", "msclkid", "ref", "mc_cid", "mc_eid"}
_UNRESERVED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
_EMAIL_LIKE_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_utm_link",
        "description": "Build a normalized campaign or app deep-link URL with canonical query ordering and sanitized UTM values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_url": {"type": "string", "description": "Target HTTPS or app URL (e.g. https://app.example.com/offer)."},
                "utm_source": {"type": "string", "description": "Traffic source (required)."},
                "utm_medium": {"type": "string", "description": "Marketing medium (required)."},
                "utm_campaign": {"type": "string", "description": "Campaign identifier (required)."},
                "utm_term": {"type": "string", "description": "Optional search keyword term."},
                "utm_content": {"type": "string", "description": "Optional creative variant tag."},
                "extra_params": {"type": "object", "description": "Optional functional query parameters."},
                "normalize_slugs": {"type": "boolean", "description": "Lowercase and hyphenate UTM values (default true)."},
                "max_length": {"type": "integer", "description": "Soft URL length limit (default 2000)."},
            },
            "required": ["base_url", "utm_source", "utm_medium", "utm_campaign"],
        },
    },
    {
        "name": "audit_campaign_url",
        "description": "Audit a campaign URL for missing required UTM tags, uppercase drift, duplicates, length overflow, and PII-like values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Campaign URL string to audit."},
                "max_length": {"type": "integer", "description": "Soft URL length limit (default 2000)."},
            },
            "required": ["url"],
        },
    },
    {
        "name": "detect_campaign_collisions",
        "description": "Detect colliding canonical URLs or duplicate UTM tuples across a batch of campaign specs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "campaigns": {"type": "array", "description": "List of {id, base_url, utm_source, utm_medium, utm_campaign, utm_content} dicts."},
            },
            "required": ["campaigns"],
        },
    },
    {
        "name": "strip_tracking_params",
        "description": "Strip known tracking query parameters from a URL while preserving functional parameters and fragments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Input URL string."},
                "extra_strip_keys": {"type": "array", "items": {"type": "string"}, "description": "Additional parameter names to strip."},
            },
            "required": ["url"],
        },
    },
]


def _pct_encode(text: str) -> str:
    raw = str(text).encode("utf-8")
    out: list[str] = []
    for b in raw:
        ch = chr(b)
        if ch in _UNRESERVED:
            out.append(ch)
        else:
            out.append(f"%{b:02X}")
    return "".join(out)


def _pct_decode(text: str) -> str:
    out = bytearray()
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "+":
            out.append(0x20)
            i += 1
        elif ch == "%" and i + 2 < n:
            hex_part = text[i + 1 : i + 3]
            if all(c in "0123456789abcdefABCDEF" for c in hex_part):
                out.append(int(hex_part, 16))
                i += 3
                continue
            out.append(ord(ch))
            i += 1
        else:
            out.extend(ch.encode("utf-8"))
            i += 1
    return out.decode("utf-8", errors="replace")


def _slugify_utm(value: str) -> str:
    s = str(value or "").strip().lower()
    s = re.sub(r"[^a-z0-9._-]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s


def _split_url(raw_url: str) -> tuple[str, list[tuple[str, str]], str]:
    text = str(raw_url or "").strip()
    if not text:
        raise ValueError("URL must not be empty")
    if "#" in text:
        before_frag, fragment = text.split("#", 1)
    else:
        before_frag, fragment = text, ""
    if "?" in before_frag:
        base, query_str = before_frag.split("?", 1)
    else:
        base, query_str = before_frag, ""

    pairs: list[tuple[str, str]] = []
    for part in query_str.split("&"):
        if not part:
            continue
        if "=" in part:
            k, v = part.split("=", 1)
            pairs.append((_pct_decode(k), _pct_decode(v)))
        else:
            pairs.append((_pct_decode(part), ""))
    return base, pairs, fragment


def _join_url(base: str, pairs: list[tuple[str, str]], fragment: str) -> str:
    query = "&".join(f"{_pct_encode(k)}={_pct_encode(v)}" for k, v in pairs)
    url = f"{base}?{query}" if query else base
    if fragment:
        url = f"{url}#{fragment}"
    return url


def build_utm_link(
    base_url: str,
    utm_source: str,
    utm_medium: str,
    utm_campaign: str,
    utm_term: str = "",
    utm_content: str = "",
    extra_params: dict[str, Any] | None = None,
    normalize_slugs: bool = True,
    max_length: int = DEFAULT_MAX_URL_LENGTH,
) -> dict[str, Any]:
    """Build a canonical campaign or app deep-link URL with normalized UTM parameters."""
    base, existing_pairs, fragment = _split_url(base_url)
    if "://" not in base:
        raise ValueError("base_url must include a scheme (e.g. https://app.example.com)")
    scheme = base.split("://", 1)[0].lower()
    warnings: list[str] = []
    if scheme == "http":
        warnings.append("Insecure HTTP scheme used; prefer HTTPS Universal/App Links.")

    param_map: dict[str, str] = {}
    for k, v in existing_pairs:
        param_map[k] = v
    if isinstance(extra_params, dict):
        for k, v in extra_params.items():
            param_map[str(k)] = str(v)

    def _norm(val: str) -> str:
        return _slugify_utm(val) if normalize_slugs else str(val).strip()

    src_n = _norm(utm_source)
    med_n = _norm(utm_medium)
    cmp_n = _norm(utm_campaign)
    if not src_n or not med_n or not cmp_n:
        raise ValueError("utm_source, utm_medium, and utm_campaign must be non-empty")

    param_map["utm_source"] = src_n
    param_map["utm_medium"] = med_n
    param_map["utm_campaign"] = cmp_n
    if utm_term.strip():
        param_map["utm_term"] = _norm(utm_term)
    if utm_content.strip():
        param_map["utm_content"] = _norm(utm_content)

    for k, v in param_map.items():
        if re.match(_EMAIL_LIKE_PATTERN, v):
            warnings.append(f"Parameter '{k}' looks like an email address; avoid putting PII in URLs.")

    ordered = sorted(param_map.items(), key=lambda item: item[0])
    final_url = _join_url(base, ordered, fragment)
    if len(final_url) > int(max_length):
        warnings.append(f"URL length ({len(final_url)}) exceeds soft limit ({max_length}).")

    return {
        "url": final_url,
        "length": len(final_url),
        "scheme": scheme,
        "utm": {k: param_map[k] for k in _UTM_KEYS if k in param_map},
        "warnings": warnings,
    }


def audit_campaign_url(
    url: str,
    max_length: int = DEFAULT_MAX_URL_LENGTH,
) -> dict[str, Any]:
    """Audit a campaign URL for hygiene, casing, duplicates, length, and PII."""
    base, pairs, fragment = _split_url(url)
    findings: list[dict[str, str]] = []
    seen_counts: dict[str, int] = {}
    last_val: dict[str, str] = {}

    for k, v in pairs:
        seen_counts[k] = seen_counts.get(k, 0) + 1
        last_val[k] = v

    if base.lower().startswith("http://"):
        findings.append({"rule_id": "DLB-001", "severity": "HIGH", "message": "URL uses insecure HTTP scheme."})
    if len(url) > int(max_length):
        findings.append({"rule_id": "DLB-002", "severity": "MEDIUM", "message": f"URL length ({len(url)}) exceeds {max_length} chars."})

    for k, cnt in sorted(seen_counts.items()):
        if cnt > 1:
            findings.append({"rule_id": "DLB-003", "severity": "MEDIUM", "message": f"Duplicate query parameter '{k}' appears {cnt} times."})

    for req in ("utm_source", "utm_medium", "utm_campaign"):
        if req not in last_val or not last_val[req].strip():
            findings.append({"rule_id": "DLB-004", "severity": "MEDIUM", "message": f"Missing required parameter '{req}'."})

    for k, v in sorted(last_val.items()):
        if k in _UTM_KEYS:
            if v != v.lower():
                findings.append({"rule_id": "DLB-005", "severity": "LOW", "message": f"UTM parameter '{k}' contains uppercase chars ('{v}')."})
            if " " in v:
                findings.append({"rule_id": "DLB-006", "severity": "LOW", "message": f"UTM parameter '{k}' contains spaces; prefer hyphens."})
        if re.match(_EMAIL_LIKE_PATTERN, v):
            findings.append({"rule_id": "DLB-007", "severity": "HIGH", "message": f"Query parameter '{k}' appears to contain an email address (PII)."})

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "passed": high_count == 0,
        "url_length": len(url),
        "param_count": len(pairs),
        "has_fragment": bool(fragment),
        "findings": findings,
    }


def detect_campaign_collisions(campaigns: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect colliding canonical URLs or duplicate UTM tuples in a batch."""
    if not isinstance(campaigns, list) or not campaigns:
        raise ValueError("campaigns must be a non-empty list")

    by_url: dict[str, list[str]] = {}
    by_utm: dict[tuple[str, ...], list[str]] = {}
    built_count = 0

    for idx, spec in enumerate(campaigns):
        if not isinstance(spec, dict):
            continue
        cid = str(spec.get("id") or f"campaign-{idx + 1}")
        res = build_utm_link(
            base_url=str(spec["base_url"]),
            utm_source=str(spec["utm_source"]),
            utm_medium=str(spec["utm_medium"]),
            utm_campaign=str(spec["utm_campaign"]),
            utm_term=str(spec.get("utm_term") or ""),
            utm_content=str(spec.get("utm_content") or ""),
        )
        built_count += 1
        by_url.setdefault(res["url"], []).append(cid)
        u = res["utm"]
        ut_key = (
            u.get("utm_source", ""),
            u.get("utm_medium", ""),
            u.get("utm_campaign", ""),
            u.get("utm_content", ""),
        )
        by_utm.setdefault(ut_key, []).append(cid)

    url_collisions = [{"url": u, "campaigns": ids} for u, ids in by_url.items() if len(ids) > 1]
    utm_collisions = [{"utm_tuple": list(k), "campaigns": ids} for k, ids in by_utm.items() if len(ids) > 1]
    return {
        "clean": not url_collisions and not utm_collisions,
        "campaign_count": built_count,
        "url_collision_count": len(url_collisions),
        "utm_collision_count": len(utm_collisions),
        "url_collisions": url_collisions,
        "utm_collisions": utm_collisions,
    }


def strip_tracking_params(
    url: str,
    extra_strip_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Strip tracking parameters while keeping functional query params and fragments."""
    base, pairs, fragment = _split_url(url)
    drop = set(_TRACKING_KEYS) | {str(k).lower() for k in (extra_strip_keys or [])}
    kept: list[tuple[str, str]] = []
    removed: list[str] = []
    for k, v in pairs:
        if k.lower() in drop:
            removed.append(k)
        else:
            kept.append((k, v))
    cleaned = _join_url(base, kept, fragment)
    return {
        "original_url": url,
        "cleaned_url": cleaned,
        "removed_keys": removed,
        "removed_count": len(removed),
        "kept_count": len(kept),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "build_utm_link":
        return build_utm_link(
            base_url=args["base_url"],
            utm_source=args["utm_source"],
            utm_medium=args["utm_medium"],
            utm_campaign=args["utm_campaign"],
            utm_term=args.get("utm_term", ""),
            utm_content=args.get("utm_content", ""),
            extra_params=args.get("extra_params"),
            normalize_slugs=args.get("normalize_slugs", True),
            max_length=args.get("max_length", DEFAULT_MAX_URL_LENGTH),
        )
    if name == "audit_campaign_url":
        return audit_campaign_url(
            url=args["url"],
            max_length=args.get("max_length", DEFAULT_MAX_URL_LENGTH),
        )
    if name == "detect_campaign_collisions":
        return detect_campaign_collisions(campaigns=args["campaigns"])
    if name == "strip_tracking_params":
        return strip_tracking_params(
            url=args["url"],
            extra_strip_keys=args.get("extra_strip_keys"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UTM, Campaign & App Deep-Link Studio CLI")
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
