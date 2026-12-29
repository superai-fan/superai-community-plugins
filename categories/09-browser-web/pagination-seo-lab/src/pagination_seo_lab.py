"""Pure-stdlib web pagination and faceted-filter crawl-budget SEO auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

PLUGIN_ID = "superai-pagination-seo-lab"

_SORT_PARAMS: frozenset[str] = frozenset({"sort", "order", "orderby", "dir", "per_page", "limit", "view"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_pagination_page",
        "description": "Audit a single paginated page for self-canonicalization, rel prev/next validity, and robots directives.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page": {"type": "integer"},
                "total_pages": {"type": "integer"},
                "url": {"type": "string"},
                "canonical": {"type": "string"},
                "prev_url": {"type": "string"},
                "next_url": {"type": "string"},
                "robots": {"type": "string"},
            },
            "required": ["page", "total_pages", "url"],
        },
    },
    {
        "name": "audit_pagination_series",
        "description": "Audit an ordered sequence of paginated page descriptors for continuity and canonical bugs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["pages"],
        },
    },
    {
        "name": "estimate_facet_explosion",
        "description": "Calculate combinatorial URL explosion across faceted filter dimensions and recommend crawl controls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "facets": {"type": "array", "items": {"type": "object"}},
                "total_pages_avg": {"type": "integer"},
                "multi_select": {"type": "boolean"},
                "budget_limit": {"type": "integer"},
            },
            "required": ["facets"],
        },
    },
    {
        "name": "simulate_facet_crawl_policy",
        "description": "Classify faceted URLs into index, canonicalize, or block actions based on parameter rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {"type": "array", "items": {"type": "string"}},
                "indexable_params": {"type": "array", "items": {"type": "string"}},
                "max_indexable_facets": {"type": "integer"},
            },
            "required": ["urls"],
        },
    },
    {
        "name": "generate_pagination_links",
        "description": "Generate canonical HTML <link> tags and HTTP Link header for a paginated URL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_url": {"type": "string"},
                "page": {"type": "integer"},
                "total_pages": {"type": "integer"},
                "page_param": {"type": "string"},
            },
            "required": ["base_url", "page", "total_pages"],
        },
    },
]


def _page_url(base_url: str, page: int, page_param: str = "page") -> str:
    split = urlsplit(base_url.strip())
    pairs = [(k, v) for k, v in parse_qsl(split.query, keep_blank_values=True) if k != page_param]
    if page > 1:
        pairs.append((page_param, str(page)))
    return urlunsplit((split.scheme, split.netloc, split.path or "/", urlencode(pairs), ""))


def _norm_url(url: str) -> str:
    s = urlsplit(url.strip())
    return urlunsplit((s.scheme.lower(), s.netloc.lower(), (s.path or "/").rstrip("/") or "/", s.query, ""))


def audit_pagination_page(
    page: int,
    total_pages: int,
    url: str,
    canonical: str | None = None,
    prev_url: str | None = None,
    next_url: str | None = None,
    robots: str | None = None,
) -> dict[str, Any]:
    """Audit a single paginated page descriptor for SEO best practices."""
    if page < 1 or total_pages < 1:
        raise ValueError("page and total_pages must be >= 1")
    findings: list[dict[str, str]] = []
    if page > total_pages:
        findings.append({"severity": "error", "code": "page_out_of_range", "message": f"Page {page} exceeds total_pages ({total_pages})"})

    norm_u = _norm_url(url)
    if not canonical:
        findings.append({"severity": "warning", "code": "missing_canonical", "message": "Each paginated page should specify a self-referencing canonical URL"})
    else:
        norm_c = _norm_url(canonical)
        if norm_c != norm_u:
            if page > 1:
                findings.append({"severity": "error", "code": "non_self_canonical_on_paginated_page", "message": f"Page {page} canonical points to '{canonical}' instead of itself; deep pages may be de-indexed"})
            else:
                findings.append({"severity": "warning", "code": "canonical_mismatch", "message": f"Canonical '{canonical}' differs from page URL '{url}'"})

    if page == 1 and prev_url:
        findings.append({"severity": "error", "code": "prev_on_first_page", "message": "Page 1 must not emit rel='prev'"})
    if page > 1 and not prev_url:
        findings.append({"severity": "warning", "code": "missing_prev_link", "message": f"Page {page} should include rel='prev'"})
    if page >= total_pages and next_url:
        findings.append({"severity": "error", "code": "next_on_last_page", "message": f"Last page ({page}) must not emit rel='next'"})
    if page < total_pages and not next_url:
        findings.append({"severity": "warning", "code": "missing_next_link", "message": f"Page {page} should include rel='next'"})

    rob = (robots or "").lower()
    if "noindex" in rob and page == 1:
        findings.append({"severity": "error", "code": "noindex_on_page_one", "message": "Page 1 should be indexable"})
    elif "noindex" in rob and "nofollow" in rob:
        findings.append({"severity": "warning", "code": "noindex_nofollow_pagination", "message": "Using nofollow on pagination blocks discovery of deeper items"})

    weights = {"error": 22, "warning": 8}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    verdict = "invalid" if any(f["severity"] == "error" for f in findings) else "warning" if findings else "valid"
    return {
        "page": page,
        "total_pages": total_pages,
        "verdict": verdict,
        "score": score,
        "finding_count": len(findings),
        "findings": findings,
    }


def audit_pagination_series(pages: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit an ordered sequence of paginated pages for continuity and canonical errors."""
    if not isinstance(pages, list) or not pages:
        raise ValueError("pages must be a non-empty list of objects")
    reports: list[dict[str, Any]] = []
    continuity_errors: list[dict[str, Any]] = []
    by_num = {int(p["page"]): p for p in pages}
    max_total = max(int(p.get("total_pages", len(pages))) for p in pages)

    for p in sorted(pages, key=lambda x: int(x["page"])):
        pnum = int(p["page"])
        rep = audit_pagination_page(
            page=pnum,
            total_pages=int(p.get("total_pages", max_total)),
            url=str(p["url"]),
            canonical=p.get("canonical"),
            prev_url=p.get("prev_url"),
            next_url=p.get("next_url"),
            robots=p.get("robots"),
        )
        reports.append(rep)
        if p.get("next_url") and (pnum + 1) in by_num:
            if _norm_url(str(p["next_url"])) != _norm_url(str(by_num[pnum + 1]["url"])):
                continuity_errors.append({"page": pnum, "code": "broken_next_chain", "expected": by_num[pnum + 1]["url"], "actual": p["next_url"]})
        if p.get("prev_url") and (pnum - 1) in by_num:
            if _norm_url(str(p["prev_url"])) != _norm_url(str(by_num[pnum - 1]["url"])):
                continuity_errors.append({"page": pnum, "code": "broken_prev_chain", "expected": by_num[pnum - 1]["url"], "actual": p["prev_url"]})

    avg_score = round(sum(r["score"] for r in reports) / len(reports), 2)
    return {
        "page_count": len(reports),
        "continuity_error_count": len(continuity_errors),
        "continuity_errors": continuity_errors,
        "average_score": avg_score,
        "pages": reports,
    }


def estimate_facet_explosion(
    facets: list[dict[str, Any]],
    total_pages_avg: int = 3,
    multi_select: bool = False,
    budget_limit: int = 10_000,
) -> dict[str, Any]:
    """Estimate combinatorial URL explosion from faceted filter dimensions."""
    if not isinstance(facets, list) or not facets:
        raise ValueError("facets must be a non-empty list of {name, values} objects")
    if total_pages_avg < 1:
        raise ValueError("total_pages_avg must be >= 1")

    combos = 1
    breakdown: list[dict[str, Any]] = []
    for f in facets:
        name = str(f.get("name", "")).strip()
        raw_vals = f.get("values", 0)
        count = len(raw_vals) if isinstance(raw_vals, list) else int(raw_vals)
        if not name or count < 0:
            raise ValueError("each facet requires non-empty 'name' and non-negative 'values'")
        # Include unselected state (+1); multi-select approximates 2^n - 1 (capped sensibly)
        factor = (1 << min(count, 20)) if multi_select else (count + 1)
        combos *= factor
        breakdown.append({"facet": name, "value_count": count, "state_factor": factor})

    total_urls = combos * total_pages_avg
    risk = "critical" if total_urls > budget_limit * 10 else "high" if total_urls > budget_limit else "moderate" if total_urls > budget_limit * 0.3 else "low"
    recommendations: list[str] = []
    if risk in ("critical", "high"):
        recommendations.append("Allow indexing only on top 1-2 high-demand facets; mark deeper combinations noindex or block in robots.txt.")
        recommendations.append("Enforce deterministic alphabetical query parameter ordering to eliminate duplicate permutations.")
    if multi_select:
        recommendations.append("Disallow crawling multi-select combinations with >1 value per facet.")

    return {
        "facet_count": len(breakdown),
        "filter_combinations": combos,
        "estimated_total_urls": total_urls,
        "budget_limit": budget_limit,
        "over_budget_factor": round(total_urls / budget_limit, 2) if budget_limit else 0.0,
        "risk_level": risk,
        "breakdown": breakdown,
        "recommendations": recommendations,
    }


def simulate_facet_crawl_policy(
    urls: list[str],
    indexable_params: list[str] | None = None,
    max_indexable_facets: int = 1,
) -> dict[str, Any]:
    """Classify faceted URLs into index, canonicalize, or block actions."""
    if not isinstance(urls, list) or not urls:
        raise ValueError("urls must be a non-empty list of strings")
    allow_set = {str(p).strip().lower() for p in (indexable_params or []) if str(p).strip()}
    counts = {"index": 0, "canonicalize": 0, "noindex_follow": 0, "block_crawl": 0}
    decisions: list[dict[str, Any]] = []

    for raw in urls:
        u = str(raw).strip()
        split = urlsplit(u)
        params = parse_qsl(split.query, keep_blank_values=True)
        keys = [k.lower() for k, _ in params]
        sort_only = [k for k in keys if k in _SORT_PARAMS]
        facets = [k for k in keys if k not in _SORT_PARAMS and k != "page"]

        disallowed_facets = [k for k in facets if k not in allow_set]
        if len(facets) > max_indexable_facets + 1 or (disallowed_facets and len(facets) >= 2):
            action = "block_crawl"
            reason = "multi_facet_combination_explosion"
        elif disallowed_facets:
            action = "noindex_follow"
            reason = f"non_indexable_facet:{','.join(sorted(set(disallowed_facets)))}"
        elif sort_only:
            action = "canonicalize"
            reason = f"sort_or_view_variant:{','.join(sorted(set(sort_only)))}"
        elif keys != sorted(keys):
            action = "canonicalize"
            reason = "unsorted_query_params"
        else:
            action = "index"
            reason = "clean_or_allowlisted_url"

        counts[action] += 1
        decisions.append({"url": u, "action": action, "reason": reason, "facet_count": len(facets)})

    return {
        "total_urls": len(urls),
        "counts": counts,
        "decisions": decisions,
    }


def generate_pagination_links(
    base_url: str,
    page: int,
    total_pages: int,
    page_param: str = "page",
) -> dict[str, Any]:
    """Generate clean canonical, prev, and next HTML tags and HTTP Link header."""
    if page < 1 or total_pages < 1 or page > total_pages:
        raise ValueError("Require 1 <= page <= total_pages")
    canonical = _page_url(base_url, page, page_param)
    prev_u = _page_url(base_url, page - 1, page_param) if page > 1 else None
    next_u = _page_url(base_url, page + 1, page_param) if page < total_pages else None

    html_tags = [f'<link rel="canonical" href="{canonical}" />']
    http_parts = [f'<{canonical}>; rel="canonical"']
    if prev_u:
        html_tags.append(f'<link rel="prev" href="{prev_u}" />')
        http_parts.append(f'<{prev_u}>; rel="prev"')
    if next_u:
        html_tags.append(f'<link rel="next" href="{next_u}" />')
        http_parts.append(f'<{next_u}>; rel="next"')

    return {
        "page": page,
        "total_pages": total_pages,
        "canonical": canonical,
        "prev_url": prev_u,
        "next_url": next_u,
        "html_tags": "\n".join(html_tags),
        "http_link_header": ", ".join(http_parts),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_pagination_page":
            res = audit_pagination_page(
                page=int(args["page"]),
                total_pages=int(args["total_pages"]),
                url=args["url"],
                canonical=args.get("canonical"),
                prev_url=args.get("prev_url"),
                next_url=args.get("next_url"),
                robots=args.get("robots"),
            )
        elif tool_name == "audit_pagination_series":
            res = audit_pagination_series(args["pages"])
        elif tool_name == "estimate_facet_explosion":
            res = estimate_facet_explosion(
                args["facets"],
                total_pages_avg=int(args.get("total_pages_avg", 3)),
                multi_select=bool(args.get("multi_select", False)),
                budget_limit=int(args.get("budget_limit", 10_000)),
            )
        elif tool_name == "simulate_facet_crawl_policy":
            res = simulate_facet_crawl_policy(
                args["urls"],
                indexable_params=args.get("indexable_params"),
                max_indexable_facets=int(args.get("max_indexable_facets", 1)),
            )
        elif tool_name == "generate_pagination_links":
            res = generate_pagination_links(
                base_url=args["base_url"],
                page=int(args["page"]),
                total_pages=int(args["total_pages"]),
                page_param=str(args.get("page_param", "page")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline pagination and facet SEO lab")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
