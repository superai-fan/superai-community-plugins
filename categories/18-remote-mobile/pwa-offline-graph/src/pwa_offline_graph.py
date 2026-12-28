"""Service-Worker Route Strategy Graph Auditor - stdlib only.

Validates declarative Service Worker route-to-strategy graphs for auth/mutation
cache leaks, shadowed matchers, fallback gaps, and precache bloat budgets;
simulates route matching and renders Mermaid diagrams.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-pwa-offline-graph"

VALID_STRATEGIES = ("cache_first", "network_first", "stale_while_revalidate", "network_only", "cache_only")
CACHE_STRATEGIES = {"cache_first", "network_first", "stale_while_revalidate", "cache_only"}
MUTATION_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_AUTH_PATH_TOKENS = ("/auth", "/login", "/logout", "/session", "/token", "/oauth", "/account", "/me")
_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_sw_routes",
        "description": "Audit declarative Service Worker route-to-strategy rules for auth/mutation cache leaks, shadowed matchers, and fallback gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "description": "List of {name, pattern, methods, strategy, cache_name, fallback, max_entries, sensitive} route dicts."},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "audit_precache_budget",
        "description": "Check Service Worker precache asset sizes against total and per-file budgets to prevent install bloat.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "description": "List of {url, bytes} precache entries."},
                "total_budget_bytes": {"type": "integer", "description": "Total precache cap in bytes (default 2097152)."},
                "per_file_cap_bytes": {"type": "integer", "description": "Single asset soft cap in bytes (default 524288)."},
            },
            "required": ["assets"],
        },
    },
    {
        "name": "simulate_sw_match",
        "description": "Simulate matching a URL path and HTTP method against ordered Service Worker route rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "URL path to match (e.g. /api/auth/login)."},
                "method": {"type": "string", "description": "HTTP method (default GET)."},
                "routes": {"type": "array", "description": "Ordered SW route rules."},
            },
            "required": ["path", "routes"],
        },
    },
    {
        "name": "render_sw_mermaid",
        "description": "Render a Mermaid flowchart LR mapping Service Worker routes to strategies and cache buckets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "description": "Declarative SW route rules."},
            },
            "required": ["routes"],
        },
    },
]


def _prefix_base(pattern: str) -> str:
    return pattern.split("*", 1)[0].split("?", 1)[0]


def audit_sw_routes(routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit declarative Service Worker route strategies for leaks and shadowing."""
    if not isinstance(routes, list) or not routes:
        return {"passed": False, "route_count": 0, "findings": [{"rule_id": "POG-000", "severity": "HIGH", "route": "", "message": "routes must be a non-empty list."}]}

    findings: list[dict[str, str]] = []

    def _add(rule_id: str, severity: str, route_name: str, message: str) -> None:
        findings.append({"rule_id": rule_id, "severity": severity, "route": route_name, "message": message})

    seen_broad: list[tuple[str, str, set[str]]] = []
    has_navigation_fallback = False

    for idx, r in enumerate(routes):
        if not isinstance(r, dict):
            _add("POG-001", "HIGH", f"routes[{idx}]", "Route entry must be an object.")
            continue
        rname = str(r.get("name") or f"route-{idx + 1}").strip()
        pattern = str(r.get("pattern") or "").strip()
        strategy = str(r.get("strategy") or "").strip().lower()
        methods = {str(m).upper() for m in (r.get("methods") or ["GET"])}
        cache_name = str(r.get("cache_name") or "").strip()
        fallback = str(r.get("fallback") or "").strip()

        if not pattern:
            _add("POG-002", "HIGH", rname, "Missing route pattern.")
            continue
        if strategy not in VALID_STRATEGIES:
            _add("POG-003", "HIGH", rname, f"Unsupported strategy '{strategy}'.")
            continue

        if fallback:
            has_navigation_fallback = True

        # Shadowing check against earlier rules
        for prev_name, prev_pat, prev_methods in seen_broad:
            if not (methods & prev_methods):
                continue
            prev_prefix = _prefix_base(prev_pat)
            if prev_pat == "*" or prev_pat == "/*" or (prev_pat.endswith("*") and pattern.startswith(prev_prefix)):
                _add("POG-004", "MEDIUM", rname, f"Route '{rname}' ({pattern}) may be shadowed by earlier broad rule '{prev_name}' ({prev_pat}).")
                break
        if "*" in pattern or "?" in pattern:
            seen_broad.append((rname, pattern, methods))

        # Mutation & auth leak checks
        mut_hits = sorted(methods & MUTATION_METHODS)
        if mut_hits and strategy in CACHE_STRATEGIES:
            _add("POG-005", "HIGH", rname, f"Unsafe caching strategy '{strategy}' applied to mutation method(s) {mut_hits}.")

        low_pat = pattern.lower()
        is_sensitive = bool(r.get("sensitive", False)) or any(tok in low_pat for tok in _AUTH_PATH_TOKENS)
        if is_sensitive and strategy in CACHE_STRATEGIES:
            _add("POG-006", "HIGH", rname, f"Sensitive/auth route '{pattern}' must use 'network_only', not '{strategy}'.")

        if "/api/" in low_pat and strategy == "cache_first":
            _add("POG-007", "MEDIUM", rname, f"API route '{pattern}' uses 'cache_first'; prefer 'network_first' or 'stale_while_revalidate'.")

        if strategy in CACHE_STRATEGIES and not cache_name:
            _add("POG-008", "LOW", rname, f"Route '{rname}' uses '{strategy}' without an explicit versioned cache_name.")
        if strategy in ("stale_while_revalidate", "cache_first") and cache_name and not r.get("max_entries"):
            _add("POG-009", "LOW", rname, f"Route '{rname}' omits max_entries cap on cache '{cache_name}'.")

    if not has_navigation_fallback:
        _add("POG-010", "LOW", "", "No route defines an offline fallback document (e.g. /offline.html).")

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_sev = 0
    for f in findings:
        counts[f["severity"]] += 1
        max_sev = max(max_sev, _SEVERITY_RANK[f["severity"]])

    return {
        "passed": max_sev < _SEVERITY_RANK["HIGH"],
        "route_count": len(routes),
        "has_fallback": has_navigation_fallback,
        "counts": counts,
        "findings": findings,
    }


def audit_precache_budget(
    assets: list[dict[str, Any]],
    total_budget_bytes: int = 2 * 1024 * 1024,
    per_file_cap_bytes: int = 512 * 1024,
) -> dict[str, Any]:
    """Audit precache asset sizes against total and per-file budgets."""
    if not isinstance(assets, list):
        raise ValueError("assets must be a list")

    total_cap = max(1024, int(total_budget_bytes))
    file_cap = max(1024, int(per_file_cap_bytes))
    total_bytes = 0
    oversized: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    duplicates: list[str] = []

    for idx, item in enumerate(assets):
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or f"/asset-{idx + 1}").strip()
        size = max(0, int(item.get("bytes", 0)))
        if url in seen_urls:
            duplicates.append(url)
            continue
        seen_urls.add(url)
        total_bytes += size
        if size > file_cap:
            oversized.append({"url": url, "bytes": size, "cap_bytes": file_cap, "excess_bytes": size - file_cap})

    oversized.sort(key=lambda x: x["bytes"], reverse=True)
    return {
        "passed": total_bytes <= total_cap and not oversized and not duplicates,
        "asset_count": len(seen_urls),
        "total_bytes": total_bytes,
        "total_budget_bytes": total_cap,
        "headroom_bytes": total_cap - total_bytes,
        "utilization_pct": round((total_bytes / total_cap) * 100.0, 2),
        "oversized_assets": oversized,
        "duplicates": duplicates,
    }


def simulate_sw_match(
    path: str,
    routes: list[dict[str, Any]],
    method: str = "GET",
) -> dict[str, Any]:
    """Match a candidate path and HTTP method against ordered SW route rules."""
    if not isinstance(routes, list):
        raise ValueError("routes must be a list")
    clean_path = str(path or "/").strip().split("?", 1)[0]
    verb = str(method or "GET").strip().upper()

    for idx, r in enumerate(routes):
        if not isinstance(r, dict):
            continue
        pat = str(r.get("pattern") or "")
        methods = {str(m).upper() for m in (r.get("methods") or ["GET"])}
        if verb not in methods:
            continue
        if fnmatch.fnmatch(clean_path, pat):
            return {
                "matched": True,
                "path": clean_path,
                "method": verb,
                "rule_index": idx,
                "route_name": str(r.get("name") or f"route-{idx + 1}"),
                "pattern": pat,
                "strategy": str(r.get("strategy") or ""),
                "cache_name": str(r.get("cache_name") or ""),
                "fallback": str(r.get("fallback") or ""),
            }

    return {
        "matched": False,
        "path": clean_path,
        "method": verb,
        "route_name": "",
        "strategy": "network_only",
        "cache_name": "",
        "fallback": "",
    }


def _mid(prefix: str, text: str) -> str:
    return f"{prefix}_" + re.sub(r"[^A-Za-z0-9_]", "_", text)


def render_sw_mermaid(routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Export a Mermaid flowchart mapping SW routes to strategies and caches."""
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")

    lines = ["flowchart LR", '    req(["Incoming Fetch"])']
    for idx, r in enumerate(routes):
        if not isinstance(r, dict):
            continue
        rname = str(r.get("name") or f"route-{idx + 1}")
        pat = str(r.get("pattern") or "*").replace('"', "'")
        strat = str(r.get("strategy") or "network_only")
        cname = str(r.get("cache_name") or "").strip()
        rn_id = _mid("r", f"{idx}_{rname}")
        st_id = _mid("s", strat)
        lines.append(f'    req --> {rn_id}["{rname}: {pat}"]')
        lines.append(f'    {rn_id} --> {st_id}{{"{strat}"}}')
        if cname:
            c_id = _mid("c", cname)
            lines.append(f'    {st_id} --> {c_id}[("{cname}")]')

    return {
        "route_count": len(routes),
        "mermaid": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_sw_routes":
        return audit_sw_routes(routes=args["routes"])
    if name == "audit_precache_budget":
        return audit_precache_budget(
            assets=args["assets"],
            total_budget_bytes=args.get("total_budget_bytes", 2 * 1024 * 1024),
            per_file_cap_bytes=args.get("per_file_cap_bytes", 512 * 1024),
        )
    if name == "simulate_sw_match":
        return simulate_sw_match(
            path=args["path"],
            routes=args["routes"],
            method=args.get("method", "GET"),
        )
    if name == "render_sw_mermaid":
        return render_sw_mermaid(routes=args["routes"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Service-Worker Route Strategy Graph Auditor CLI")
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
