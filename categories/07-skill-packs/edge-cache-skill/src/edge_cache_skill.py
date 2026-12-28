"""Offline CDN and edge-caching architecture review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-edge-cache-skill"

_NOISY_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "msclkid",
    "ref",
    "ts",
    "timestamp",
    "nonce",
    "_",
    "cache_bust",
    "rand",
}
_HIGH_VARIANCE_HEADERS = {"user-agent", "accept-language", "referer", "x-forwarded-for", "x-client-ip"}
_PRIVATE_HEADERS = {"authorization", "cookie", "x-auth-token", "x-api-key", "x-session-id"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_cache_keys",
        "description": "Audit route cache keys for noisy params, private header leaks, and normalization.",
        "input_schema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "evaluate_ttl_policy",
        "description": "Evaluate s-maxage, stale-while-revalidate, stale-if-error, and hit-ratio targets.",
        "input_schema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "check_stampede_protection",
        "description": "Audit singleflight coalescing, TTL jitter, soft expiry, and fallback protections.",
        "input_schema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
                "min_peak_rps_for_coalescing": {"type": "integer"},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "audit_purge_strategy",
        "description": "Audit purge mechanisms, surrogate keys, blast radius, and propagation SLAs.",
        "input_schema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
                "max_purge_sla_seconds": {"type": "integer"},
            },
            "required": ["policies"],
        },
    },
    {
        "name": "render_edge_cache_review",
        "description": "Render a Markdown CDN/edge-caching architecture review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "service_name": {"type": "string"},
                "cache_key_routes": {"type": "array", "items": {"type": "object"}},
                "ttl_routes": {"type": "array", "items": {"type": "object"}},
                "stampede_routes": {"type": "array", "items": {"type": "object"}},
                "purge_policies": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["service_name"],
        },
    },
]


def _audit_cache_keys(args: dict[str, Any]) -> dict[str, Any]:
    routes = args.get("routes")
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")

    blockers: list[str] = []
    warnings: list[str] = []
    findings: list[dict[str, Any]] = []

    for item in routes:
        if not isinstance(item, dict) or not item.get("path"):
            raise ValueError("each route requires a path")
        path = str(item["path"]).strip()
        headers = [str(h).strip().lower() for h in item.get("key_headers", [])]
        qparams = [str(q).strip().lower() for q in item.get("key_query_params", [])]
        sort_qs = bool(item.get("sort_query_params", False))
        contains_pii = bool(item.get("contains_pii", False))
        public_cache = bool(item.get("public_cache", True))
        cache_control = str(item.get("cache_control", "")).strip().lower()

        issues: list[str] = []
        if contains_pii and public_cache and ("private" not in cache_control and "no-store" not in cache_control):
            issues.append("pii_in_public_edge_cache")
            blockers.append(f"Route '{path}' may cache PII publicly; set private or no-store.")

        priv_hdrs = sorted(set(headers) & _PRIVATE_HEADERS)
        if priv_hdrs and public_cache:
            issues.append("private_header_in_key")
            blockers.append(f"Route '{path}' includes sensitive header(s) {priv_hdrs} in shared cache key.")

        noisy_q = sorted(set(qparams) & _NOISY_QUERY_PARAMS)
        if noisy_q:
            issues.append("noisy_query_params")
            warnings.append(f"Route '{path}' cache key includes noisy tracking/bust params: {noisy_q}.")

        hv_hdrs = sorted(set(headers) & _HIGH_VARIANCE_HEADERS)
        if hv_hdrs:
            issues.append("high_variance_header")
            warnings.append(f"Route '{path}' varies on high-cardinality header(s): {hv_hdrs}.")

        if qparams and not sort_qs:
            issues.append("unsorted_query_params")
            warnings.append(f"Route '{path}' should sort/normalize query params to avoid duplicate keys.")

        if len(qparams) > 6:
            issues.append("excessive_query_key_dimensions")
            warnings.append(f"Route '{path}' uses {len(qparams)} query params in cache key (> 6).")

        findings.append({
            "path": path,
            "clean": len(issues) == 0,
            "noisy_query_params": noisy_q,
            "private_headers": priv_hdrs,
            "high_variance_headers": hv_hdrs,
            "issues": issues,
        })

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_routes": len(routes),
        "clean_routes": sum(1 for f in findings if f["clean"]),
        "blockers": blockers,
        "warnings": warnings,
        "routes": findings,
    }


def _evaluate_ttl_policy(args: dict[str, Any]) -> dict[str, Any]:
    routes = args.get("routes")
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []
    hit_ratios: list[float] = []

    for item in routes:
        if not isinstance(item, dict) or not item.get("path"):
            raise ValueError("each route requires a path")
        path = str(item["path"]).strip()
        s_maxage = int(item.get("s_maxage", 0))
        swr = int(item.get("swr", 0))
        sie = int(item.get("sie", 0))
        target_hr = float(item.get("target_hit_ratio", 0.85))
        observed_hr = item.get("observed_hit_ratio")
        origin_shield = bool(item.get("origin_shield", False))
        immutable = bool(item.get("immutable", False))

        if not (0.0 < target_hr <= 1.0):
            raise ValueError(f"target_hit_ratio for '{path}' must be in (0, 1]")

        issues: list[str] = []
        if s_maxage <= 0 and not immutable:
            issues.append("missing_or_zero_s_maxage")
            blockers.append(f"Route '{path}' has s_maxage <= 0 and is not marked immutable.")
        elif 0 < s_maxage < 15:
            issues.append("micro_ttl_churn")
            warnings.append(f"Route '{path}' uses very short TTL ({s_maxage}s); consider SWR or longer s-maxage.")

        if not immutable and swr <= 0:
            issues.append("missing_swr")
            warnings.append(f"Route '{path}' should define stale-while-revalidate (swr) for smooth refreshes.")
        if sie <= 0:
            issues.append("missing_sie")
            warnings.append(f"Route '{path}' lacks stale-if-error (sie) resilience against origin outages.")
        if not origin_shield and s_maxage > 0 and s_maxage < 3600:
            issues.append("no_origin_shield")
            warnings.append(f"Route '{path}' has short/medium TTL without an origin shield tier.")

        hr_val: float | None = None
        if observed_hr is not None:
            hr_val = float(observed_hr)
            if not (0.0 <= hr_val <= 1.0):
                raise ValueError(f"observed_hit_ratio for '{path}' must be in [0, 1]")
            hit_ratios.append(hr_val)
            if hr_val < target_hr - 0.15:
                issues.append("hit_ratio_far_below_target")
                blockers.append(f"Route '{path}' hit ratio ({round(hr_val * 100, 1)}%) lags target ({round(target_hr * 100, 1)}%).")
            elif hr_val < target_hr:
                issues.append("hit_ratio_below_target")
                warnings.append(f"Route '{path}' hit ratio ({round(hr_val * 100, 1)}%) below target ({round(target_hr * 100, 1)}%).")

        details.append({
            "path": path,
            "s_maxage": s_maxage,
            "swr": swr,
            "sie": sie,
            "origin_shield": origin_shield,
            "target_hit_ratio": target_hr,
            "observed_hit_ratio": hr_val,
            "issues": issues,
        })

    avg_hr = round(sum(hit_ratios) / len(hit_ratios), 4) if hit_ratios else None
    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_routes": len(routes),
        "avg_observed_hit_ratio": avg_hr,
        "blockers": blockers,
        "warnings": warnings,
        "routes": details,
    }


def _check_stampede_protection(args: dict[str, Any]) -> dict[str, Any]:
    routes = args.get("routes")
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")
    min_rps = int(args.get("min_peak_rps_for_coalescing", 100))

    blockers: list[str] = []
    warnings: list[str] = []
    results: list[dict[str, Any]] = []

    for item in routes:
        if not isinstance(item, dict) or not item.get("path"):
            raise ValueError("each route requires a path")
        path = str(item["path"]).strip()
        peak_rps = int(item.get("peak_rps", 0))
        coalescing = bool(item.get("coalescing_enabled", False))
        jitter_pct = float(item.get("ttl_jitter_pct", 0.0))
        soft_expiry = bool(item.get("soft_expiry", False))
        fallback_stale = bool(item.get("serve_stale_on_error", False))
        origin_limit = bool(item.get("origin_rate_limit", False))

        score = 0
        if coalescing:
            score += 35
        if jitter_pct >= 5.0:
            score += 20
        if soft_expiry:
            score += 20
        if fallback_stale:
            score += 15
        if origin_limit:
            score += 10

        issues: list[str] = []
        if peak_rps >= min_rps and not coalescing:
            issues.append("missing_coalescing_on_hot_route")
            blockers.append(f"Hot route '{path}' ({peak_rps} rps) lacks singleflight coalescing.")
        if jitter_pct < 5.0:
            issues.append("low_or_missing_ttl_jitter")
            warnings.append(f"Route '{path}' TTL jitter ({jitter_pct}%) should be >= 5% to spread expirations.")
        if not fallback_stale:
            issues.append("no_stale_fallback")
            warnings.append(f"Route '{path}' should enable serve_stale_on_error.")
        if peak_rps >= min_rps and not soft_expiry:
            issues.append("no_soft_expiry")
            warnings.append(f"Hot route '{path}' should consider soft expiry/background refresh.")

        results.append({
            "path": path,
            "peak_rps": peak_rps,
            "protection_score": score,
            "issues": issues,
        })

    avg_score = round(sum(r["protection_score"] for r in results) / len(results), 1)
    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "average_protection_score": avg_score,
        "blockers": blockers,
        "warnings": warnings,
        "routes": results,
    }


def _audit_purge_strategy(args: dict[str, Any]) -> dict[str, Any]:
    policies = args.get("policies")
    if not isinstance(policies, list) or not policies:
        raise ValueError("policies must be a non-empty list")
    max_sla = int(args.get("max_purge_sla_seconds", 60))

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for pol in policies:
        if not isinstance(pol, dict) or not pol.get("scope"):
            raise ValueError("each purge policy requires a scope")
        scope = str(pol["scope"]).strip()
        mode = str(pol.get("mode", "")).strip().lower()
        uses_tags = bool(pol.get("surrogate_keys", False))
        sla_sec = int(pol.get("purge_sla_seconds", 0))
        rate_limited = bool(pol.get("purge_rate_limit", False))
        audit_log = bool(pol.get("audit_logging", False))

        issues: list[str] = []
        if mode in {"purge_all", "global", "flush_all"}:
            issues.append("global_flush_antipattern")
            blockers.append(f"Scope '{scope}' relies on global purge ('{mode}'); use surrogate keys or versioned URLs.")
        elif mode not in {"surrogate_key", "tag", "versioned_url", "single_url", "prefix"}:
            issues.append("unknown_purge_mode")
            warnings.append(f"Scope '{scope}' uses unrecognized purge mode '{mode}'.")
        if mode == "prefix" and not rate_limited:
            issues.append("unbounded_prefix_purge")
            warnings.append(f"Scope '{scope}' prefix purge should be rate-limited to avoid origin storms.")
        if not uses_tags and mode != "versioned_url":
            issues.append("no_surrogate_keys")
            warnings.append(f"Scope '{scope}' should emit Surrogate-Key / cache-tag headers.")
        if sla_sec <= 0 or sla_sec > max_sla:
            issues.append("purge_sla_exceeded")
            warnings.append(f"Scope '{scope}' purge SLA ({sla_sec}s) exceeds target ({max_sla}s) or is unset.")
        if not audit_log:
            issues.append("missing_purge_audit_log")
            warnings.append(f"Scope '{scope}' should record purge events in an audit log.")

        details.append({
            "scope": scope,
            "mode": mode,
            "surrogate_keys": uses_tags,
            "purge_sla_seconds": sla_sec,
            "issues": issues,
        })

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_policies": len(policies),
        "blockers": blockers,
        "warnings": warnings,
        "policies": details,
    }


def _render_edge_cache_review(args: dict[str, Any]) -> dict[str, Any]:
    service_name = str(args.get("service_name", "")).strip()
    if not service_name:
        raise ValueError("service_name is required")

    sections: list[str] = [f"# Edge Cache Architecture Review: {service_name}", ""]
    statuses: list[str] = []

    if args.get("cache_key_routes"):
        r = _audit_cache_keys({"routes": args["cache_key_routes"]})
        statuses.append(r["status"])
        sections.extend([
            "## 1. Cache Keys",
            f"- Status: **{r['status']}** (`{r['clean_routes']}/{r['total_routes']}` clean)",
        ])
        for msg in r["blockers"]:
            sections.append(f"- Blocker: {msg}")
        for msg in r["warnings"]:
            sections.append(f"- Warning: {msg}")
        sections.append("")

    if args.get("ttl_routes"):
        r = _evaluate_ttl_policy({"routes": args["ttl_routes"]})
        statuses.append(r["status"])
        sections.extend([
            "## 2. TTL & SWR Policy",
            f"- Status: **{r['status']}** (avg hit ratio: `{r['avg_observed_hit_ratio']}`)",
        ])
        for msg in r["blockers"]:
            sections.append(f"- Blocker: {msg}")
        sections.append("")

    if args.get("stampede_routes"):
        r = _check_stampede_protection({"routes": args["stampede_routes"]})
        statuses.append(r["status"])
        sections.extend([
            "## 3. Stampede Protection",
            f"- Status: **{r['status']}** (avg score: `{r['average_protection_score']}/100`)",
            "",
        ])

    if args.get("purge_policies"):
        r = _audit_purge_strategy({"policies": args["purge_policies"]})
        statuses.append(r["status"])
        sections.extend([
            "## 4. Purge Strategy",
            f"- Status: **{r['status']}** (`{r['total_policies']}` policies)",
            "",
        ])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "service_name": service_name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_cache_keys": _audit_cache_keys,
    "evaluate_ttl_policy": _evaluate_ttl_policy,
    "check_stampede_protection": _check_stampede_protection,
    "audit_purge_strategy": _audit_purge_strategy,
    "render_edge_cache_review": _render_edge_cache_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="edge-cache-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
