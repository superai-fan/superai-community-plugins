"""Mobile API cache freshness, SWR, and cellular savings planner (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-cache-ttl"

_VOLATILITY_MAX_TTL: dict[str, int] = {
    "realtime": 0,
    "high": 60,
    "medium": 600,
    "low": 86400,
    "static": 604800,
}
_SAFE_METHODS = frozenset({"GET", "HEAD"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_cache_policies",
        "description": "Audit mobile API cache TTL, SWR, PII safety, and offline read-cache policies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["endpoints"],
        },
    },
    {
        "name": "estimate_cellular_savings",
        "description": "Estimate daily cellular data savings and cache hit ratios for endpoints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
                "session_window_s": {"type": "integer"},
            },
            "required": ["endpoints"],
        },
    },
    {
        "name": "build_cache_header_plan",
        "description": "Generate HTTP Cache-Control headers and client offline policies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["endpoints"],
        },
    },
    {
        "name": "simulate_stale_exposure",
        "description": "Calculate worst-case staleness windows and stale-read probability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["endpoints"],
        },
    },
]


def _normalize_endpoints(endpoints: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(endpoints, list):
        raise ValueError("endpoints must be a list")
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(endpoints):
        if not isinstance(item, dict) or not item.get("endpoint"):
            raise ValueError(f"endpoints[{idx}] must include endpoint")
        vol = str(item.get("volatility") or "medium").strip().lower()
        if vol not in _VOLATILITY_MAX_TTL:
            raise ValueError(f"endpoints[{idx}].volatility invalid: {vol}")
        ttl = int(item.get("ttl_s", 0))
        swr = int(item.get("swr_s", 0))
        if ttl < 0 or swr < 0:
            raise ValueError(f"endpoints[{idx}] ttl_s and swr_s must be >= 0")
        out.append({
            "endpoint": str(item["endpoint"]).strip(),
            "method": str(item.get("method") or "GET").strip().upper(),
            "volatility": vol,
            "ttl_s": ttl,
            "swr_s": swr,
            "offline_ok": bool(item.get("offline_ok", False)),
            "contains_pii": bool(item.get("contains_pii", False)),
            "scope": str(item.get("scope") or ("private" if item.get("contains_pii") else "public")).strip().lower(),
            "avg_payload_kb": max(0.0, float(item.get("avg_payload_kb", 12.0))),
            "daily_calls": max(0, int(item.get("daily_calls", 100))),
            "update_interval_s": max(0.0, float(item.get("update_interval_s", 3600.0))),
        })
    return out


def audit_cache_policies(endpoints: list[dict[str, Any]]) -> dict[str, Any]:
    """Check endpoint caching safety, freshness limits, SWR, and offline coverage."""
    norm = _normalize_endpoints(endpoints)
    findings: list[dict[str, str]] = []

    for ep in norm:
        name = ep["endpoint"]
        max_ttl = _VOLATILITY_MAX_TTL[ep["volatility"]]
        if ep["method"] not in _SAFE_METHODS and (ep["ttl_s"] > 0 or ep["swr_s"] > 0):
            findings.append({
                "endpoint": name,
                "code": "CCH-001",
                "severity": "critical",
                "message": f"Mutating method {ep['method']} must not be cached.",
            })
        if ep["contains_pii"] and ep["scope"] == "public":
            findings.append({
                "endpoint": name,
                "code": "CCH-002",
                "severity": "critical",
                "message": "Endpoint containing PII must use private/no-store scope, never public.",
            })
        if ep["ttl_s"] > max_ttl:
            findings.append({
                "endpoint": name,
                "code": "CCH-003",
                "severity": "warning",
                "message": f"ttl_s {ep['ttl_s']} exceeds recommended ceiling {max_ttl}s for volatility '{ep['volatility']}'.",
            })
        if ep["method"] in _SAFE_METHODS and ep["volatility"] in {"low", "medium", "static"} and ep["ttl_s"] == 0:
            findings.append({
                "endpoint": name,
                "code": "CCH-004",
                "severity": "warning",
                "message": "Cacheable read endpoint has ttl_s=0; wastes cellular data and latency.",
            })
        if ep["method"] in _SAFE_METHODS and ep["ttl_s"] > 0 and ep["swr_s"] == 0 and not ep["contains_pii"]:
            findings.append({
                "endpoint": name,
                "code": "CCH-005",
                "severity": "info",
                "message": "Consider adding stale-while-revalidate window for smoother flaky-network UX.",
            })
        if ep["volatility"] in {"low", "static"} and ep["method"] in _SAFE_METHODS and not ep["offline_ok"]:
            findings.append({
                "endpoint": name,
                "code": "CCH-006",
                "severity": "info",
                "message": "Low-volatility read endpoint could enable offline_ok read fallback.",
            })

    crit = sum(1 for f in findings if f["severity"] == "critical")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if warn > 0 else "pass")
    score = max(0, 100 - crit * 30 - warn * 10)
    return {
        "plugin_id": PLUGIN_ID,
        "endpoint_count": len(norm),
        "status": status,
        "score": score,
        "critical_count": crit,
        "warning_count": warn,
        "findings": findings,
    }


def estimate_cellular_savings(
    endpoints: list[dict[str, Any]],
    session_window_s: int = 1800,
) -> dict[str, Any]:
    """Estimate daily cellular traffic reduction using effective cache lifetimes."""
    if session_window_s <= 0:
        raise ValueError("session_window_s must be > 0")
    norm = _normalize_endpoints(endpoints)

    total_raw_kb = 0.0
    total_saved_kb = 0.0
    rows: list[dict[str, Any]] = []
    for ep in norm:
        raw_kb = ep["daily_calls"] * ep["avg_payload_kb"]
        total_raw_kb += raw_kb
        if ep["method"] not in _SAFE_METHODS or ep["ttl_s"] + ep["swr_s"] == 0:
            hit_ratio = 0.0
        else:
            effective_s = ep["ttl_s"] + ep["swr_s"] * 0.5
            hit_ratio = min(0.95, 1.0 - math.exp(-effective_s / float(session_window_s)))
        saved_kb = raw_kb * hit_ratio
        total_saved_kb += saved_kb
        rows.append({
            "endpoint": ep["endpoint"],
            "raw_daily_kb": round(raw_kb, 2),
            "estimated_hit_ratio": round(hit_ratio, 3),
            "saved_daily_kb": round(saved_kb, 2),
            "remaining_daily_kb": round(raw_kb - saved_kb, 2),
        })

    overall_pct = round((total_saved_kb / total_raw_kb) * 100.0, 2) if total_raw_kb > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "session_window_s": session_window_s,
        "total_raw_daily_mb": round(total_raw_kb / 1024.0, 3),
        "total_saved_daily_mb": round(total_saved_kb / 1024.0, 3),
        "overall_savings_pct": overall_pct,
        "endpoints": rows,
    }


def build_cache_header_plan(endpoints: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate HTTP Cache-Control headers and client offline fallback policies."""
    norm = _normalize_endpoints(endpoints)
    plans: list[dict[str, Any]] = []
    for ep in norm:
        if ep["method"] not in _SAFE_METHODS or ep["volatility"] == "realtime":
            header = "no-store"
            client_mode = "network_only"
        elif ep["ttl_s"] == 0:
            header = "private, no-cache" if ep["contains_pii"] else "no-cache"
            client_mode = "revalidate_always"
        else:
            scope = "private" if ep["contains_pii"] or ep["scope"] == "private" else "public"
            parts = [scope, f"max-age={ep['ttl_s']}"]
            if ep["swr_s"] > 0:
                parts.append(f"stale-while-revalidate={ep['swr_s']}")
            if ep["offline_ok"] and not ep["contains_pii"]:
                parts.append(f"stale-if-error={max(ep['ttl_s'], 3600)}")
            header = ", ".join(parts)
            client_mode = "cache_first_offline" if ep["offline_ok"] else "cache_first"
        plans.append({
            "endpoint": ep["endpoint"],
            "method": ep["method"],
            "cache_control": header,
            "client_strategy": client_mode,
            "offline_ok": ep["offline_ok"] and not ep["contains_pii"],
        })
    return {"plugin_id": PLUGIN_ID, "count": len(plans), "plans": plans}


def simulate_stale_exposure(endpoints: list[dict[str, Any]]) -> dict[str, Any]:
    """Calculate worst-case staleness windows and expected stale-read probabilities."""
    norm = _normalize_endpoints(endpoints)
    rows: list[dict[str, Any]] = []
    for ep in norm:
        worst_s = ep["ttl_s"] + ep["swr_s"]
        if worst_s == 0 or ep["update_interval_s"] <= 0:
            prob_stale = 0.0
        else:
            prob_stale = min(1.0, 1.0 - math.exp(-(worst_s * 0.5) / ep["update_interval_s"]))
        risk = "high" if prob_stale >= 0.5 else ("medium" if prob_stale >= 0.15 else "low")
        rows.append({
            "endpoint": ep["endpoint"],
            "worst_case_staleness_s": worst_s,
            "update_interval_s": ep["update_interval_s"],
            "stale_read_probability": round(prob_stale, 3),
            "risk": risk,
        })
    return {"plugin_id": PLUGIN_ID, "endpoints": rows}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for mobile-cache-ttl."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_cache_policies":
        return audit_cache_policies(**args)
    if name == "estimate_cellular_savings":
        return estimate_cellular_savings(**args)
    if name == "build_cache_header_plan":
        return build_cache_header_plan(**args)
    if name == "simulate_stale_exposure":
        return simulate_stale_exposure(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Mobile API cache freshness planner.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
