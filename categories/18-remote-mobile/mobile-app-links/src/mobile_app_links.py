"""Cross-platform iOS/Android deep-link route conflict and fallback auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-app-links"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_route_parity",
        "description": "Cross-check iOS universal links, Android intent filters, and web fallback routes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ios_paths": {"type": "array", "items": {"type": "string"}},
                "android_patterns": {"type": "array", "items": {"type": "string"}},
                "web_routes": {"type": "array", "items": {"type": "string"}},
                "sample_paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["ios_paths", "android_patterns", "web_routes", "sample_paths"],
        },
    },
    {
        "name": "resolve_deep_link",
        "description": "Test a single path against iOS, Android, and Web route definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "ios_paths": {"type": "array", "items": {"type": "string"}},
                "android_patterns": {"type": "array", "items": {"type": "string"}},
                "web_routes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["path", "ios_paths", "android_patterns", "web_routes"],
        },
    },
    {
        "name": "find_route_conflicts",
        "description": "Detect duplicate or wildcard-shadowed route rules inside a list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "string"}},
                "platform": {"type": "string", "enum": ["ios", "android", "web"]},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "render_route_matrix_md",
        "description": "Render a Markdown route parity table across iOS, Android, and Web.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ios_paths": {"type": "array", "items": {"type": "string"}},
                "android_patterns": {"type": "array", "items": {"type": "string"}},
                "web_routes": {"type": "array", "items": {"type": "string"}},
                "sample_paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["ios_paths", "android_patterns", "web_routes", "sample_paths"],
        },
    },
]


def _normalize_path(raw: str) -> str:
    clean = str(raw or "").strip()
    if "://" in clean:
        _, rest = clean.split("://", 1)
        clean = "/" + rest.split("/", 1)[1] if "/" in rest else "/"
    clean = clean.split("?", 1)[0].split("#", 1)[0]
    if not clean.startswith("/"):
        clean = "/" + clean
    return clean


def _normalize_android_pat(pat: str) -> str:
    p = str(pat or "").strip()
    p = p.replace(".*", "*").replace(".+", "*")
    if not p.startswith("/"):
        p = "/" + p
    return p


def _match_pattern(path: str, pattern: str, is_android: bool = False) -> bool:
    norm_path = _normalize_path(path)
    norm_pat = _normalize_android_pat(pattern) if is_android else _normalize_path(pattern)
    if norm_pat.endswith("/*"):
        prefix = norm_pat[:-1]
        if norm_path.startswith(prefix):
            return True
    return fnmatch.fnmatchcase(norm_path, norm_pat)


def _first_match(path: str, patterns: list[str], is_android: bool = False) -> str | None:
    for pat in patterns:
        if _match_pattern(path, pat, is_android=is_android):
            return pat
    return None


def _is_more_general(broad: str, narrow: str, is_android: bool = False) -> bool:
    b = _normalize_android_pat(broad) if is_android else _normalize_path(broad)
    n = _normalize_android_pat(narrow) if is_android else _normalize_path(narrow)
    if b == n:
        return False
    if b in {"/*", "*"}:
        return True
    if b.endswith("/*"):
        prefix = b[:-1]
        return n.startswith(prefix)
    if b.endswith("*"):
        prefix = b[:-1]
        return n.startswith(prefix)
    return False


def find_route_conflicts(routes: list[str], platform: str = "ios") -> dict[str, Any]:
    """Detect duplicate patterns and wildcard rules that shadow more specific routes."""
    if not isinstance(routes, list):
        raise ValueError("routes must be a list")
    if platform not in {"ios", "android", "web"}:
        raise ValueError("platform must be ios, android, or web")
    is_android = platform == "android"

    conflicts: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    for idx, pat in enumerate(routes):
        norm = _normalize_android_pat(pat) if is_android else _normalize_path(pat)
        if norm in seen:
            conflicts.append({
                "kind": "duplicate",
                "earlier_index": seen[norm],
                "later_index": idx,
                "earlier": routes[seen[norm]],
                "later": pat,
            })
        else:
            seen[norm] = idx

    for i in range(len(routes)):
        for j in range(i + 1, len(routes)):
            if _is_more_general(routes[i], routes[j], is_android=is_android):
                conflicts.append({
                    "kind": "wildcard_shadow",
                    "earlier_index": i,
                    "later_index": j,
                    "earlier": routes[i],
                    "later": routes[j],
                })

    return {
        "plugin_id": PLUGIN_ID,
        "platform": platform,
        "route_count": len(routes),
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
    }


def resolve_deep_link(
    path: str,
    ios_paths: list[str],
    android_patterns: list[str],
    web_routes: list[str],
) -> dict[str, Any]:
    """Resolve a single path against iOS, Android, and Web route definitions."""
    norm = _normalize_path(path)
    ios_hit = _first_match(norm, ios_paths, is_android=False)
    and_hit = _first_match(norm, android_patterns, is_android=True)
    web_hit = _first_match(norm, web_routes, is_android=False)
    return {
        "plugin_id": PLUGIN_ID,
        "path": norm,
        "ios_match": ios_hit,
        "android_match": and_hit,
        "web_match": web_hit,
        "parity_ok": (ios_hit is not None) == (and_hit is not None),
        "has_web_fallback": web_hit is not None,
    }


def audit_route_parity(
    ios_paths: list[str],
    android_patterns: list[str],
    web_routes: list[str],
    sample_paths: list[str],
) -> dict[str, Any]:
    """Audit cross-platform route coverage, shadowing conflicts, and web fallbacks."""
    if not all(isinstance(x, list) for x in (ios_paths, android_patterns, web_routes, sample_paths)):
        raise ValueError("All route and sample arguments must be lists")

    findings: list[dict[str, str]] = []
    results: list[dict[str, Any]] = []
    for sp in sample_paths:
        res = resolve_deep_link(sp, ios_paths, android_patterns, web_routes)
        results.append(res)
        if not res["parity_ok"]:
            missing = "android" if res["ios_match"] else "ios"
            findings.append({
                "code": "APL-001",
                "severity": "high",
                "path": res["path"],
                "message": f"Platform parity mismatch: missing {missing} route handler.",
            })
        if (res["ios_match"] or res["android_match"]) and not res["has_web_fallback"]:
            findings.append({
                "code": "APL-002",
                "severity": "warning",
                "path": res["path"],
                "message": "App route lacks web fallback route.",
            })
        if not res["ios_match"] and not res["android_match"] and not res["has_web_fallback"]:
            findings.append({
                "code": "APL-003",
                "severity": "critical",
                "path": res["path"],
                "message": "Dead-end path matched no iOS, Android, or Web handler.",
            })

    for plat, rlist in (("ios", ios_paths), ("android", android_patterns), ("web", web_routes)):
        conf = find_route_conflicts(rlist, platform=plat)
        for c in conf["conflicts"]:
            findings.append({
                "code": "APL-004",
                "severity": "warning",
                "path": str(c["later"]),
                "message": f"{plat} {c['kind']}: '{c['earlier']}' shadows '{c['later']}'.",
            })

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "status": status,
        "sample_count": len(sample_paths),
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "resolutions": results,
        "findings": findings,
    }


def render_route_matrix_md(
    ios_paths: list[str],
    android_patterns: list[str],
    web_routes: list[str],
    sample_paths: list[str],
) -> dict[str, Any]:
    """Export a Markdown cross-platform route coverage table."""
    audit = audit_route_parity(ios_paths, android_patterns, web_routes, sample_paths)
    lines = [
        "# Mobile Deep-Link Route Parity Matrix",
        f"- **Status**: `{audit['status']}` (critical: {audit['critical_count']}, high: {audit['high_count']}, warning: {audit['warning_count']})",
        "",
        "| Path | iOS | Android | Web | Parity |",
        "| --- | --- | --- | --- | :---: |",
    ]
    for r in audit["resolutions"]:
        lines.append(
            f"| `{r['path']}` | {r['ios_match'] or '-'} | {r['android_match'] or '-'} | "
            f"{r['web_match'] or '-'} | {'ok' if r['parity_ok'] else 'DIFF'} |"
        )
    return {"plugin_id": PLUGIN_ID, "status": audit["status"], "markdown_matrix": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for mobile-app-links."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_route_parity":
        return audit_route_parity(**args)
    if name == "resolve_deep_link":
        return resolve_deep_link(**args)
    if name == "find_route_conflicts":
        return find_route_conflicts(**args)
    if name == "render_route_matrix_md":
        return render_route_matrix_md(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Cross-platform deep-link route conflict auditor.")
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
