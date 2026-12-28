"""Offline HTML <head> social, SEO, icon completeness, and truncation preview auditor."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-html-meta-social"

_PLATFORM_LIMITS = {
    "google_serp": {"title": 60, "description": 160},
    "opengraph_share": {"title": 65, "description": 155},
    "twitter_summary_large": {"title": 70, "description": 200},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_head_metadata",
        "description": "Extract title, meta name/property tags, canonical URL, icons, and html lang from HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_meta_completeness",
        "description": "Audit SEO, OpenGraph, Twitter Card, and icon metadata completeness and conflicts.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "preview_truncation",
        "description": "Preview title and description truncation across search and social platforms.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "generate_missing_meta",
        "description": "Generate starter HTML <meta>/<link> snippets for missing head metadata tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "fallback_url": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "head_meta_summary",
        "description": "Combine extraction, completeness audit, and truncation previews into one report.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
]


class _HeadMetaParser(HTMLParser):
    """Extract SEO, OpenGraph, Twitter, and icon metadata from HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lang: str | None = None
        self.charset: str | None = None
        self.title_parts: list[str] = []
        self._in_title = False
        self.meta_name: dict[str, list[str]] = {}
        self.meta_prop: dict[str, list[str]] = {}
        self.canonicals: list[str] = []
        self.icons: list[dict[str, str]] = []
        self.manifest_href: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): ("" if v is None else v.strip()) for k, v in attrs}
        if t == "html" and attr_map.get("lang"):
            self.lang = attr_map["lang"]
        elif t == "title":
            self._in_title = True
        elif t == "meta":
            if attr_map.get("charset"):
                self.charset = attr_map["charset"].lower()
            name = attr_map.get("name", "").lower()
            prop = attr_map.get("property", "").lower()
            content = attr_map.get("content", "")
            if name:
                self.meta_name.setdefault(name, []).append(content)
            if prop:
                self.meta_prop.setdefault(prop, []).append(content)
        elif t == "link":
            rel_tokens = {tok.lower() for tok in attr_map.get("rel", "").split()}
            href = attr_map.get("href", "")
            if "canonical" in rel_tokens and href:
                self.canonicals.append(href)
            if "icon" in rel_tokens or "apple-touch-icon" in rel_tokens:
                self.icons.append({"rel": " ".join(sorted(rel_tokens)), "href": href, "sizes": attr_map.get("sizes", "")})
            if "manifest" in rel_tokens and href:
                self.manifest_href = href

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False


def _parse_head(html: str) -> dict[str, Any]:
    parser = _HeadMetaParser()
    parser.feed(html)
    parser.close()
    title = " ".join("".join(parser.title_parts).split())
    return {
        "lang": parser.lang,
        "charset": parser.charset,
        "title": title or None,
        "description": parser.meta_name.get("description", [None])[0] or None,
        "viewport": parser.meta_name.get("viewport", [None])[0] or None,
        "robots": parser.meta_name.get("robots", [None])[0] or None,
        "canonical": parser.canonicals[0] if parser.canonicals else None,
        "canonical_count": len(parser.canonicals),
        "og": {k: v[0] for k, v in parser.meta_prop.items() if k.startswith("og:")},
        "twitter": {
            k: v[0]
            for k, v in {**parser.meta_prop, **parser.meta_name}.items()
            if k.startswith("twitter:")
        },
        "icons": parser.icons,
        "manifest_href": parser.manifest_href,
        "duplicate_meta": sorted(
            [k for k, v in parser.meta_name.items() if len(v) > 1]
            + [k for k, v in parser.meta_prop.items() if len(v) > 1]
        ),
    }


def _truncate(text: str | None, limit: int) -> dict[str, Any]:
    if not text:
        return {"text": "", "length": 0, "limit": limit, "truncated": False}
    clean = " ".join(text.split())
    is_trunc = len(clean) > limit
    preview = (clean[: limit - 1].rstrip() + "…") if is_trunc else clean
    return {"text": preview, "length": len(clean), "limit": limit, "truncated": is_trunc}


def _extract_head_metadata(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    return _parse_head(html)


def _audit_meta_completeness(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    meta = _parse_head(html)
    findings: list[dict[str, Any]] = []
    penalty = 0

    for field, code, sev, pts in (
        (meta["charset"], "missing_charset", "low", 4),
        (meta["lang"], "missing_html_lang", "medium", 8),
        (meta["viewport"], "missing_viewport", "medium", 8),
        (meta["title"], "missing_title", "high", 15),
        (meta["description"], "missing_description", "high", 12),
        (meta["canonical"], "missing_canonical", "medium", 8),
    ):
        if not field:
            findings.append({"code": code, "severity": sev, "message": f"Head metadata is missing ({code})."})
            penalty += pts

    for og_key in ("og:title", "og:description", "og:image", "og:url", "og:type"):
        if not meta["og"].get(og_key):
            findings.append({"code": "missing_og_tag", "severity": "medium", "tag": og_key, "message": f"Missing OpenGraph tag '{og_key}'."})
            penalty += 5

    for tw_key in ("twitter:card", "twitter:title"):
        if not meta["twitter"].get(tw_key):
            findings.append({"code": "missing_twitter_tag", "severity": "low", "tag": tw_key, "message": f"Missing Twitter Card tag '{tw_key}'."})
            penalty += 3

    if not meta["icons"]:
        findings.append({"code": "missing_favicon", "severity": "low", "message": "No favicon or apple-touch-icon <link> found."})
        penalty += 4

    if meta["canonical_count"] > 1:
        findings.append({"code": "duplicate_canonical", "severity": "high", "message": "Multiple canonical link tags detected."})
        penalty += 12
    if meta["duplicate_meta"]:
        findings.append({"code": "duplicate_meta_tags", "severity": "medium", "tags": meta["duplicate_meta"], "message": f"Duplicate meta tags: {', '.join(meta['duplicate_meta'])}."})
        penalty += 6

    og_img = meta["og"].get("og:image", "")
    if og_img and not og_img.lower().startswith("https://"):
        findings.append({"code": "insecure_og_image", "severity": "medium", "url": og_img, "message": "og:image should use an absolute https:// URL."})
        penalty += 8

    og_url = meta["og"].get("og:url")
    if meta["canonical"] and og_url and meta["canonical"].rstrip("/") != og_url.rstrip("/"):
        findings.append({"code": "canonical_og_url_mismatch", "severity": "low", "canonical": meta["canonical"], "og_url": og_url, "message": "canonical URL differs from og:url."})
        penalty += 4

    return {
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


def _preview_truncation(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    meta = _parse_head(html)
    previews: dict[str, Any] = {}
    for platform, limits in _PLATFORM_LIMITS.items():
        title = meta["og"].get("og:title") if platform == "opengraph_share" else (meta["twitter"].get("twitter:title") if platform == "twitter_summary_large" else meta["title"])
        desc = meta["og"].get("og:description") if platform == "opengraph_share" else meta["description"]
        previews[platform] = {
            "title": _truncate(title or meta["title"], limits["title"]),
            "description": _truncate(desc or meta["description"], limits["description"]),
        }
    return {"previews": previews}


def _generate_missing_meta(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    meta = _parse_head(html)
    url = str(args.get("fallback_url", "https://example.com/")).strip() or "https://example.com/"
    title = meta["title"] or "Page Title"
    desc = meta["description"] or "Page description summary."
    snippets: list[str] = []

    if not meta["charset"]:
        snippets.append('<meta charset="utf-8">')
    if not meta["viewport"]:
        snippets.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
    if not meta["canonical"]:
        snippets.append(f'<link rel="canonical" href="{url}">')
    if not meta["og"].get("og:title"):
        snippets.append(f'<meta property="og:title" content="{title}">')
    if not meta["og"].get("og:description"):
        snippets.append(f'<meta property="og:description" content="{desc}">')
    if not meta["og"].get("og:url"):
        snippets.append(f'<meta property="og:url" content="{meta["canonical"] or url}">')
    if not meta["og"].get("og:type"):
        snippets.append('<meta property="og:type" content="website">')
    if not meta["twitter"].get("twitter:card"):
        snippets.append('<meta name="twitter:card" content="summary_large_image">')
    return {"snippet_count": len(snippets), "snippets": snippets, "html": "\n".join(snippets)}


def _head_meta_summary(args: dict[str, Any]) -> dict[str, Any]:
    meta = _extract_head_metadata(args)
    audit = _audit_meta_completeness(args)
    previews = _preview_truncation(args)
    return {
        "overall_score": audit["score"],
        "metadata": meta,
        "audit": audit,
        "previews": previews["previews"],
    }


_HANDLERS = {
    "extract_head_metadata": _extract_head_metadata,
    "audit_meta_completeness": _audit_meta_completeness,
    "preview_truncation": _preview_truncation,
    "generate_missing_meta": _generate_missing_meta,
    "head_meta_summary": _head_meta_summary,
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
    parser = argparse.ArgumentParser(description="Offline HTML head social & SEO metadata auditor.")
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
