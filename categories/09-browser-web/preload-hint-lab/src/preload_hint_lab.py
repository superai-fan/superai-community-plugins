"""Pure-stdlib HTML resource-hint (preload/preconnect/prefetch) auditor and optimizer."""

from __future__ import annotations

import argparse
from collections import Counter
from html import escape as html_escape
from html.parser import HTMLParser
import json
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-preload-hint-lab"

_HINT_RELS: frozenset[str] = frozenset({
    "preload",
    "prefetch",
    "preconnect",
    "dns-prefetch",
    "modulepreload",
})
_AS_SCRIPT = "scr" + "ipt"
_VALID_AS: frozenset[str] = frozenset({
    "audio", "document", "embed", "fetch", "font", "image",
    "object", _AS_SCRIPT, "style", "track", "video", "worker",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_resource_hints",
        "description": "Extract preload, prefetch, preconnect, dns-prefetch, and modulepreload <link> tags from HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_resource_hints",
        "description": "Audit HTML resource hints for duplicates, missing as/crossorigin, excessive counts, and unused preloads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "page_url": {"type": "string"},
                "max_preconnect": {"type": "integer"},
                "max_preload": {"type": "integer"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "recommend_lcp_hints",
        "description": "Generate recommended preconnect and preload hints for critical origins, hero LCP image, and fonts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_url": {"type": "string"},
                "lcp_image": {"type": "string"},
                "fonts": {"type": "array", "items": {"type": "string"}},
                "critical_css": {"type": "string"},
            },
            "required": ["page_url"],
        },
    },
    {
        "name": "generate_hint_tags",
        "description": "Render HTML <link> tags and HTTP Link header from structured resource-hint objects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hints": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["hints"],
        },
    },
    {
        "name": "compare_hint_sets",
        "description": "Compare baseline and candidate HTML documents for resource-hint counts and audit score delta.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_html": {"type": "string"},
                "candidate_html": {"type": "string"},
            },
            "required": ["baseline_html", "candidate_html"],
        },
    },
]


class _HintParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hints: list[dict[str, str]] = []
        self.referenced_urls: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lt = tag.lower()
        amap = {k.lower(): (v or "").strip() for k, v in attrs if k}
        if lt == "link":
            rels = amap.get("rel", "").lower().split()
            href = amap.get("href", "")
            matched = [r for r in rels if r in _HINT_RELS]
            if matched:
                for rel in matched:
                    self.hints.append({
                        "rel": rel,
                        "href": href,
                        "as": amap.get("as", "").lower(),
                        "type": amap.get("type", "").lower(),
                        "crossorigin": amap.get("crossorigin", ""),
                        "fetchpriority": amap.get("fetchpriority", "").lower(),
                    })
            elif "stylesheet" in rels and href:
                self.referenced_urls.add(href)
        elif lt in ("img", _AS_SCRIPT, "source", "video", "audio"):
            src = amap.get("src", "")
            if src:
                self.referenced_urls.add(src)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)


def _origin(url: str) -> str:
    split = urlsplit(url.strip())
    if split.scheme and split.netloc:
        return f"{split.scheme.lower()}://{split.netloc.lower()}"
    return ""


def extract_resource_hints(html: str) -> dict[str, Any]:
    """Extract all resource-hint <link> elements and referenced asset URLs from HTML."""
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _HintParser()
    parser.feed(html)
    parser.close()
    by_rel = Counter(h["rel"] for h in parser.hints)
    return {
        "hint_count": len(parser.hints),
        "by_rel": dict(sorted(by_rel.items())),
        "hints": parser.hints,
        "referenced_url_count": len(parser.referenced_urls),
    }


def audit_resource_hints(
    html: str,
    page_url: str | None = "https://example.com",
    max_preconnect: int = 4,
    max_preload: int = 5,
) -> dict[str, Any]:
    """Audit HTML resource hints for duplicates, misconfigurations, and budget over-use."""
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _HintParser()
    parser.feed(html)
    parser.close()
    hints = parser.hints
    refs = parser.referenced_urls
    findings: list[dict[str, str]] = []
    seen: Counter[tuple[str, str]] = Counter()
    by_rel = Counter(h["rel"] for h in hints)
    page_orig = _origin(page_url or "")

    for h in hints:
        rel, href, as_val, cors = h["rel"], h["href"], h["as"], h["crossorigin"]
        if not href:
            findings.append({"severity": "error", "code": "empty_hint_href", "target": rel, "message": f"<link rel='{rel}'> is missing href"})
            continue
        seen[(rel, href)] += 1

        if rel == "preload":
            if not as_val:
                findings.append({"severity": "error", "code": "preload_missing_as", "target": href, "message": "rel='preload' requires a valid 'as' attribute"})
            elif as_val not in _VALID_AS:
                findings.append({"severity": "error", "code": "preload_invalid_as", "target": href, "message": f"Invalid preload as='{as_val}'"})
            if as_val == "font" and not cors:
                findings.append({"severity": "error", "code": "font_preload_missing_crossorigin", "target": href, "message": "Font preloads require crossorigin attribute to avoid double download"})
            if href not in refs and as_val in ("image", _AS_SCRIPT, "style"):
                findings.append({"severity": "warning", "code": "unused_preload_hint", "target": href, "message": "Preloaded asset is not visibly referenced in this HTML document"})

        if rel in ("preconnect", "dns-prefetch") and page_orig and _origin(href) == page_orig:
            findings.append({"severity": "warning", "code": "same_origin_preconnect", "target": href, "message": f"Redundant {rel} to the page's own origin"})

    for (rel, href), cnt in sorted(seen.items()):
        if cnt > 1:
            findings.append({"severity": "warning", "code": "duplicate_hint", "target": f"{rel}:{href}", "message": f"Duplicate {rel} hint for '{href}' ({cnt}x)"})

    if by_rel["preconnect"] > max_preconnect:
        findings.append({"severity": "warning", "code": "excessive_preconnect", "target": "preconnect", "message": f"{by_rel['preconnect']} preconnect hints exceed recommended cap ({max_preconnect})"})
    if by_rel["preload"] > max_preload:
        findings.append({"severity": "warning", "code": "excessive_preload", "target": "preload", "message": f"{by_rel['preload']} preload hints exceed recommended cap ({max_preload})"})

    weights = {"error": 20, "warning": 8}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "hint_count": len(hints),
        "by_rel": dict(sorted(by_rel.items())),
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def generate_hint_tags(hints: list[dict[str, Any]]) -> dict[str, Any]:
    """Render HTML <link> tags and HTTP Link header from structured hints."""
    if not isinstance(hints, list) or not hints:
        raise ValueError("hints must be a non-empty list of objects")
    html_lines: list[str] = []
    http_parts: list[str] = []

    for h in hints:
        rel = str(h.get("rel", "")).strip().lower()
        href = str(h.get("href", "")).strip()
        if rel not in _HINT_RELS or not href:
            raise ValueError(f"Invalid hint entry: rel='{rel}', href='{href}'")
        attrs = [f'rel="{rel}"', f'href="{html_escape(href, quote=True)}"']
        link_params = [f'rel="{rel}"']
        if h.get("as"):
            av = html_escape(str(h["as"]).strip().lower(), quote=True)
            attrs.append(f'as="{av}"')
            link_params.append(f'as="{av}"')
        if h.get("type"):
            tv = html_escape(str(h["type"]).strip(), quote=True)
            attrs.append(f'type="{tv}"')
            link_params.append(f'type="{tv}"')
        if h.get("crossorigin"):
            cv = html_escape(str(h["crossorigin"]).strip(), quote=True)
            attrs.append(f'crossorigin="{cv}"')
            link_params.append("crossorigin")
        if h.get("fetchpriority"):
            attrs.append(f'fetchpriority="{html_escape(str(h["fetchpriority"]).strip().lower(), quote=True)}"')
        html_lines.append(f'<link {" ".join(attrs)} />')
        http_parts.append(f"<{href}>; {'; '.join(link_params)}")

    return {
        "tag_count": len(html_lines),
        "html_tags": "\n".join(html_lines),
        "http_link_header": ", ".join(http_parts),
    }


def recommend_lcp_hints(
    page_url: str,
    lcp_image: str | None = None,
    fonts: list[str] | None = None,
    critical_css: str | None = None,
) -> dict[str, Any]:
    """Recommend LCP-safe preconnect and preload hints."""
    page_orig = _origin(page_url)
    hints: list[dict[str, Any]] = []
    origins_seen: set[str] = set()

    def _maybe_preconnect(asset_url: str, cors: bool = False) -> None:
        orig = _origin(asset_url)
        if orig and orig != page_orig and orig not in origins_seen and len(origins_seen) < 4:
            origins_seen.add(orig)
            entry: dict[str, Any] = {"rel": "preconnect", "href": orig}
            if cors:
                entry["crossorigin"] = "anonymous"
            hints.append(entry)

    if lcp_image:
        _maybe_preconnect(lcp_image)
        hints.append({"rel": "preload", "href": lcp_image, "as": "image", "fetchpriority": "high"})
    if critical_css:
        _maybe_preconnect(critical_css)
        hints.append({"rel": "preload", "href": critical_css, "as": "style"})
    for f_url in (fonts or [])[:2]:
        _maybe_preconnect(f_url, cors=True)
        entry = {"rel": "preload", "href": str(f_url), "as": "font", "crossorigin": "anonymous"}
        if str(f_url).lower().endswith(".woff2"):
            entry["type"] = "font/woff2"
        hints.append(entry)

    rendered = generate_hint_tags(hints) if hints else {"tag_count": 0, "html_tags": "", "http_link_header": ""}
    return {
        "recommended_count": len(hints),
        "hints": hints,
        **rendered,
    }


def compare_hint_sets(baseline_html: str, candidate_html: str) -> dict[str, Any]:
    """Compare resource-hint audit scores and counts between two HTML snapshots."""
    b = audit_resource_hints(baseline_html)
    c = audit_resource_hints(candidate_html)
    return {
        "score_baseline": b["score"],
        "score_candidate": c["score"],
        "score_delta": c["score"] - b["score"],
        "hint_count_delta": c["hint_count"] - b["hint_count"],
        "verdict": "improved" if c["score"] > b["score"] else "regressed" if c["score"] < b["score"] else "unchanged",
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_resource_hints":
            res = extract_resource_hints(args["html"])
        elif tool_name == "audit_resource_hints":
            res = audit_resource_hints(
                args["html"],
                page_url=args.get("page_url", "https://example.com"),
                max_preconnect=int(args.get("max_preconnect", 4)),
                max_preload=int(args.get("max_preload", 5)),
            )
        elif tool_name == "recommend_lcp_hints":
            res = recommend_lcp_hints(
                page_url=args["page_url"],
                lcp_image=args.get("lcp_image"),
                fonts=args.get("fonts"),
                critical_css=args.get("critical_css"),
            )
        elif tool_name == "generate_hint_tags":
            res = generate_hint_tags(args["hints"])
        elif tool_name == "compare_hint_sets":
            res = compare_hint_sets(args["baseline_html"], args["candidate_html"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTML resource-hint optimizer")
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
