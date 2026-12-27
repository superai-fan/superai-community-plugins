"""Offline multi-locale canonical, pagination, hreflang, and robots-directive matrix auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-html-canonical-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_canonical_matrix",
        "description": "Audit canonical URLs for self-referencing, missing values, HTTP downgrades, and cross-locale errors.",
        "inputSchema": {
            "type": "object",
            "properties": {"pages": {"type": "array"}},
            "required": ["pages"],
        },
    },
    {
        "name": "audit_hreflang_reciprocity",
        "description": "Check bidirectional hreflang return links and x-default coverage across page metadata specs.",
        "inputSchema": {
            "type": "object",
            "properties": {"pages": {"type": "array"}},
            "required": ["pages"],
        },
    },
    {
        "name": "audit_robots_conflicts",
        "description": "Flag robots noindex directives that conflict with canonical or hreflang targets.",
        "inputSchema": {
            "type": "object",
            "properties": {"pages": {"type": "array"}},
            "required": ["pages"],
        },
    },
    {
        "name": "audit_pagination_links",
        "description": "Audit pagination prev/next references for broken links, loops, and canonical errors.",
        "inputSchema": {
            "type": "object",
            "properties": {"pages": {"type": "array"}},
            "required": ["pages"],
        },
    },
    {
        "name": "canonical_matrix_summary",
        "description": "Run combined canonical, hreflang, robots, and pagination audits over a multi-locale page matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {"pages": {"type": "array"}},
            "required": ["pages"],
        },
    },
]


def _validate_pages(args: dict[str, Any]) -> list[dict[str, Any]]:
    pages = args.get("pages")
    if not isinstance(pages, list):
        raise ValueError("pages must be a list of page metadata objects")
    out: list[dict[str, Any]] = []
    for idx, p in enumerate(pages, start=1):
        if not isinstance(p, dict) or not isinstance(p.get("url"), str) or not p["url"].strip():
            raise ValueError(f"page #{idx} must be an object with non-empty 'url'")
        out.append(p)
    return out


def _robots_tokens(page: dict[str, Any]) -> set[str]:
    raw = page.get("robots", "")
    if isinstance(raw, list):
        return {str(x).strip().lower() for x in raw if str(x).strip()}
    if isinstance(raw, str):
        return {x.strip().lower() for x in raw.split(",") if x.strip()}
    return set()


def _audit_canonical_matrix(args: dict[str, Any]) -> dict[str, Any]:
    pages = _validate_pages(args)
    by_url = {p["url"].strip(): p for p in pages}
    findings: list[dict[str, Any]] = []
    penalty = 0

    for page in pages:
        url = page["url"].strip()
        canon = page.get("canonical")
        if not canon or not isinstance(canon, str):
            findings.append({"code": "missing_canonical", "severity": "medium", "url": url, "message": "Page is missing a canonical URL."})
            penalty += 10
            continue
        canon = canon.strip()
        if url.startswith("https://") and canon.startswith("http://"):
            findings.append({"code": "canonical_scheme_downgrade", "severity": "high", "url": url, "canonical": canon, "message": "HTTPS page canonicalizes to plain HTTP."})
            penalty += 18
        if canon != url:
            target = by_url.get(canon)
            if target and page.get("locale") and target.get("locale") and page["locale"] != target["locale"]:
                findings.append({"code": "cross_locale_canonical", "severity": "high", "url": url, "canonical": canon, "message": f"Locale '{page['locale']}' canonicalizes to different locale '{target['locale']}'."})
                penalty += 20
            elif target and target.get("canonical") and target["canonical"].strip() != canon:
                findings.append({"code": "canonical_chain", "severity": "high", "url": url, "canonical": canon, "message": "Canonical target itself points to another canonical URL (chain)."})
                penalty += 16
            elif canon not in by_url:
                findings.append({"code": "external_or_unlisted_canonical", "severity": "info", "url": url, "canonical": canon, "message": "Canonical points outside the provided page matrix."})

    return {
        "page_count": len(pages),
        "finding_count": len(findings),
        "score": max(0, 100 - penalty),
        "findings": findings,
    }


def _audit_hreflang_reciprocity(args: dict[str, Any]) -> dict[str, Any]:
    pages = _validate_pages(args)
    by_url = {p["url"].strip(): p for p in pages}
    findings: list[dict[str, Any]] = []
    penalty = 0
    has_x_default = False

    for page in pages:
        url = page["url"].strip()
        alts = page.get("alternates") or {}
        if not isinstance(alts, dict):
            raise ValueError(f"alternates for {url} must be an object mapping locale -> URL")
        if not alts:
            continue
        if "x-default" in alts:
            has_x_default = True
        locale = page.get("locale")
        if locale and alts.get(locale) != url:
            findings.append({"code": "missing_self_hreflang", "severity": "medium", "url": url, "locale": locale, "message": f"Page '{url}' lacks a self-referencing hreflang entry for '{locale}'."})
            penalty += 10
        for alt_loc, alt_url in alts.items():
            alt_url = str(alt_url).strip()
            if alt_loc == "x-default":
                continue
            target = by_url.get(alt_url)
            if target is None:
                continue
            back_alts = target.get("alternates") or {}
            if url not in {str(v).strip() for v in back_alts.values()}:
                findings.append({"code": "non_reciprocal_hreflang", "severity": "high", "url": url, "target": alt_url, "locale": alt_loc, "message": f"Missing reciprocal hreflang return link from '{alt_url}' back to '{url}'."})
                penalty += 15

    if any(p.get("alternates") for p in pages) and not has_x_default:
        findings.append({"code": "missing_x_default", "severity": "low", "message": "Multi-locale matrix has no x-default alternate link."})
        penalty += 5

    return {
        "page_count": len(pages),
        "finding_count": len(findings),
        "score": max(0, 100 - penalty),
        "findings": findings,
    }


def _audit_robots_conflicts(args: dict[str, Any]) -> dict[str, Any]:
    pages = _validate_pages(args)
    by_url = {p["url"].strip(): p for p in pages}
    findings: list[dict[str, Any]] = []
    penalty = 0

    canonical_targets = {p["canonical"].strip() for p in pages if isinstance(p.get("canonical"), str) and p["canonical"].strip()}
    hreflang_targets = {
        str(v).strip()
        for p in pages
        for v in (p.get("alternates") or {}).values()
        if isinstance(v, str)
    }

    for page in pages:
        url = page["url"].strip()
        robots = _robots_tokens(page)
        if "noindex" in robots:
            if url in canonical_targets:
                findings.append({"code": "noindex_canonical_target", "severity": "high", "url": url, "message": "Page is marked noindex yet targeted as a canonical URL."})
                penalty += 25
            if url in hreflang_targets:
                findings.append({"code": "noindex_hreflang_target", "severity": "high", "url": url, "message": "Page is marked noindex yet referenced in hreflang alternates."})
                penalty += 20
        canon = page.get("canonical")
        if isinstance(canon, str) and canon.strip() in by_url and canon.strip() != url:
            if "noindex" in _robots_tokens(by_url[canon.strip()]):
                findings.append({"code": "canonical_to_noindex", "severity": "high", "url": url, "canonical": canon.strip(), "message": "Canonical points to a page marked noindex."})
                penalty += 20

    return {
        "page_count": len(pages),
        "finding_count": len(findings),
        "score": max(0, 100 - penalty),
        "findings": findings,
    }


def _audit_pagination_links(args: dict[str, Any]) -> dict[str, Any]:
    pages = _validate_pages(args)
    by_url = {p["url"].strip(): p for p in pages}
    findings: list[dict[str, Any]] = []
    penalty = 0

    for page in pages:
        url = page["url"].strip()
        prev_url = page.get("prev")
        next_url = page.get("next")
        if prev_url == url or next_url == url:
            findings.append({"code": "pagination_self_loop", "severity": "high", "url": url, "message": "Pagination prev/next points to the page itself."})
            penalty += 20
        if isinstance(next_url, str) and next_url.strip() in by_url:
            nxt = by_url[next_url.strip()]
            if nxt.get("prev") != url:
                findings.append({"code": "broken_pagination_backlink", "severity": "medium", "url": url, "next": next_url.strip(), "message": "Next page's 'prev' does not point back to this page."})
                penalty += 12
        canon = page.get("canonical")
        if (prev_url or next_url) and isinstance(canon, str) and canon.strip() != url:
            if prev_url and canon.strip() == prev_url:
                findings.append({"code": "paginated_page_canonical_to_prev", "severity": "medium", "url": url, "canonical": canon.strip(), "message": "Paginated page should normally self-canonicalize rather than pointing to previous page."})
                penalty += 10

    return {
        "page_count": len(pages),
        "finding_count": len(findings),
        "score": max(0, 100 - penalty),
        "findings": findings,
    }


def _canonical_matrix_summary(args: dict[str, Any]) -> dict[str, Any]:
    canon = _audit_canonical_matrix(args)
    hreflang = _audit_hreflang_reciprocity(args)
    robots = _audit_robots_conflicts(args)
    paging = _audit_pagination_links(args)
    overall = round((canon["score"] * 0.3) + (hreflang["score"] * 0.3) + (robots["score"] * 0.25) + (paging["score"] * 0.15))
    return {
        "overall_score": overall,
        "page_count": canon["page_count"],
        "canonical_audit": canon,
        "hreflang_audit": hreflang,
        "robots_audit": robots,
        "pagination_audit": paging,
    }


_HANDLERS = {
    "audit_canonical_matrix": _audit_canonical_matrix,
    "audit_hreflang_reciprocity": _audit_hreflang_reciprocity,
    "audit_robots_conflicts": _audit_robots_conflicts,
    "audit_pagination_links": _audit_pagination_links,
    "canonical_matrix_summary": _canonical_matrix_summary,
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
    parser = argparse.ArgumentParser(description="Offline multi-locale canonical matrix auditor.")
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
