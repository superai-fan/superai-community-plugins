"""Multi-tier browser, edge, and origin cache TTL matrix planner (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-edge-ttl-matrix"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_tier_hierarchy",
        "description": "Audit browser, edge, and origin TTL hierarchies for pinning, leaks, and herd risk.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
                "max_propagation_s": {"type": "integer"},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "compute_propagation_bounds",
        "description": "Calculate worst-case invalidation propagation seconds and shielding ratios.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "generate_cache_headers",
        "description": "Generate Cache-Control, Edge-Cache-Control, and Vary headers per route.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "render_ttl_matrix_md",
        "description": "Render a Markdown 3-tier TTL matrix report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
                "max_propagation_s": {"type": "integer"},
            },
            "required": ["routes"],
        },
    },
]


def _normalize_routes(routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(routes, list):
        raise ValueError("routes must be a list")
    out: list[dict[str, Any]] = []
    for idx, r in enumerate(routes):
        if not isinstance(r, dict) or not r.get("route"):
            raise ValueError(f"routes[{idx}] must include route")
        b = int(r.get("browser_ttl_s", 0))
        e = int(r.get("edge_ttl_s", 0))
        o = int(r.get("origin_ttl_s", 0))
        swr = int(r.get("swr_s", 0))
        if min(b, e, o, swr) < 0:
            raise ValueError(f"routes[{idx}] TTL values must be >= 0")
        out.append({
            "route": str(r["route"]).strip(),
            "browser_ttl_s": b,
            "edge_ttl_s": e,
            "origin_ttl_s": o,
            "swr_s": swr,
            "contains_auth": bool(r.get("contains_auth", False)),
            "has_jitter": bool(r.get("has_jitter", False)),
            "purge_supported": bool(r.get("purge_supported", True)),
            "vary": [str(v).strip() for v in (r.get("vary") or []) if str(v).strip()],
        })
    return out


def audit_tier_hierarchy(
    routes: list[dict[str, Any]],
    max_propagation_s: int = 86400,
) -> dict[str, Any]:
    """Audit browser/edge/origin TTL hierarchies for inversion, leaks, and herd alignment."""
    if max_propagation_s < 1:
        raise ValueError("max_propagation_s must be >= 1")
    norm = _normalize_routes(routes)
    findings: list[dict[str, str]] = []

    for r in norm:
        name = r["route"]
        b, e, o = r["browser_ttl_s"], r["edge_ttl_s"], r["origin_ttl_s"]
        if r["contains_auth"] and (e > 0 or o > 0):
            findings.append({
                "route": name,
                "code": "TTL-001",
                "severity": "critical",
                "message": "Authenticated response must not be cached at shared edge or origin proxy tiers.",
            })
        if not r["contains_auth"] and b > e and e > 0:
            findings.append({
                "route": name,
                "code": "TTL-002",
                "severity": "high",
                "message": f"Inverted TTL: browser_ttl_s ({b}s) > edge_ttl_s ({e}s) pins stale clients past edge purge.",
            })
        if not r["contains_auth"] and e > o and o > 0:
            findings.append({
                "route": name,
                "code": "TTL-003",
                "severity": "warning",
                "message": f"edge_ttl_s ({e}s) exceeds origin_ttl_s ({o}s); verify intended shield behavior.",
            })
        if e >= 300 and not r["has_jitter"]:
            findings.append({
                "route": name,
                "code": "TTL-004",
                "severity": "warning",
                "message": "Shared edge TTL >= 300s without jitter risks synchronized expiry thundering herd.",
            })
        total_prop = b + e + o + r["swr_s"]
        if total_prop > max_propagation_s and not r["purge_supported"]:
            findings.append({
                "route": name,
                "code": "TTL-005",
                "severity": "high",
                "message": f"Worst-case propagation {total_prop}s exceeds {max_propagation_s}s without purge support.",
            })
        if any(v.lower() == "cookie" for v in r["vary"]) and e > 0:
            findings.append({
                "route": name,
                "code": "TTL-006",
                "severity": "warning",
                "message": "Vary: Cookie fragments edge cache hit ratio severely.",
            })

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "route_count": len(norm),
        "status": status,
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "findings": findings,
    }


def compute_propagation_bounds(routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute worst-case invalidation propagation delay and origin-shield ratios."""
    norm = _normalize_routes(routes)
    rows: list[dict[str, Any]] = []
    for r in norm:
        total_prop = r["browser_ttl_s"] + r["edge_ttl_s"] + r["origin_ttl_s"] + r["swr_s"]
        aligned_risk = (not r["has_jitter"]) and (r["edge_ttl_s"] > 0 and r["edge_ttl_s"] == r["origin_ttl_s"])
        shield_ratio = round(r["edge_ttl_s"] / max(1, r["browser_ttl_s"]), 2) if r["browser_ttl_s"] > 0 else float(r["edge_ttl_s"])
        rows.append({
            "route": r["route"],
            "worst_case_propagation_s": total_prop,
            "edge_to_browser_ratio": shield_ratio,
            "synchronized_expiry_risk": aligned_risk,
        })
    return {"plugin_id": PLUGIN_ID, "routes": rows}


def generate_cache_headers(routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Emit Cache-Control, Edge-Cache-Control, and Vary headers per route."""
    norm = _normalize_routes(routes)
    out: list[dict[str, Any]] = []
    for r in norm:
        if r["contains_auth"]:
            cc = "private, no-store"
            edge_cc = "no-store"
        elif r["browser_ttl_s"] == 0 and r["edge_ttl_s"] == 0:
            cc = "no-cache"
            edge_cc = "no-cache"
        else:
            parts = ["public", f"max-age={r['browser_ttl_s']}"]
            if r["edge_ttl_s"] > 0:
                parts.append(f"s-maxage={r['edge_ttl_s']}")
            if r["swr_s"] > 0:
                parts.append(f"stale-while-revalidate={r['swr_s']}")
            cc = ", ".join(parts)
            edge_parts = [f"max-age={r['edge_ttl_s']}"]
            if r["swr_s"] > 0:
                edge_parts.append(f"stale-while-revalidate={r['swr_s']}")
            edge_cc = ", ".join(edge_parts)

        vary_hdr = ", ".join(r["vary"]) if r["vary"] else "Accept-Encoding"
        out.append({
            "route": r["route"],
            "cache_control": cc,
            "edge_cache_control": edge_cc,
            "vary": vary_hdr,
        })
    return {"plugin_id": PLUGIN_ID, "count": len(out), "headers": out}


def render_ttl_matrix_md(
    routes: list[dict[str, Any]],
    max_propagation_s: int = 86400,
) -> dict[str, Any]:
    """Render a Markdown 3-tier cache TTL matrix and propagation budget table."""
    audit = audit_tier_hierarchy(routes, max_propagation_s=max_propagation_s)
    bounds = {b["route"]: b for b in compute_propagation_bounds(routes)["routes"]}
    norm = _normalize_routes(routes)
    lines = [
        "# Multi-Tier Edge Cache TTL Matrix",
        f"- **Status**: `{audit['status']}` (critical: {audit['critical_count']}, high: {audit['high_count']}, warning: {audit['warning_count']})",
        "",
        "| Route | Browser (s) | Edge (s) | Origin (s) | SWR (s) | Max Prop (s) | Jitter |",
        "| --- | ---: | ---: | ---: | ---: | ---: | :---: |",
    ]
    for r in norm:
        prop = bounds[r["route"]]["worst_case_propagation_s"]
        lines.append(
            f"| `{r['route']}` | {r['browser_ttl_s']} | {r['edge_ttl_s']} | {r['origin_ttl_s']} | "
            f"{r['swr_s']} | {prop} | {'yes' if r['has_jitter'] else 'no'} |"
        )
    return {"plugin_id": PLUGIN_ID, "status": audit["status"], "markdown_matrix": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for edge-ttl-matrix."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_tier_hierarchy":
        return audit_tier_hierarchy(**args)
    if name == "compute_propagation_bounds":
        return compute_propagation_bounds(**args)
    if name == "generate_cache_headers":
        return generate_cache_headers(**args)
    if name == "render_ttl_matrix_md":
        return render_ttl_matrix_md(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Multi-tier browser/edge/origin cache TTL planner.")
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
