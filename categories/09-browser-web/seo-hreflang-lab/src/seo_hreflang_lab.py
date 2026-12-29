"""Pure-stdlib international SEO hreflang cluster validator and XML sitemap generator."""

from __future__ import annotations

import argparse
from collections import Counter
from html import escape as html_escape
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-seo-hreflang-lab"

_TAG_RE = re.compile(r"^([a-zA-Z]{2,3})(?:-([a-zA-Z]{4}))?(?:-([a-zA-Z]{2}|\d{3}))?$")
_SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
_XHTML_NS = "http://www.w3.org/1999/xhtml"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_bcp47_tag",
        "description": "Validate and canonicalize an hreflang BCP 47 language/script/region tag or x-default.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tag": {"type": "string"},
            },
            "required": ["tag"],
        },
    },
    {
        "name": "extract_hreflang_from_html",
        "description": "Extract <link rel='alternate' hreflang='...'> tags from raw HTML via html.parser.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_hreflang_cluster",
        "description": "Audit a multi-page hreflang cluster for reciprocal pairs, self-references, duplicates, and x-default.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pages": {"type": "object", "description": "Map of page URL -> list of {lang, url} alternates."},
            },
            "required": ["pages"],
        },
    },
    {
        "name": "generate_sitemap_hreflang_xml",
        "description": "Generate an XML sitemap <urlset> snippet containing xhtml:link hreflang alternates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alternates": {"type": "array", "items": {"type": "object"}},
                "lastmod": {"type": "string"},
            },
            "required": ["alternates"],
        },
    },
    {
        "name": "generate_html_hreflang_tags",
        "description": "Generate clean HTML <link rel='alternate' hreflang='...'> tags for a page group.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alternates": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["alternates"],
        },
    },
]


class _HreflangParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.alternates: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "link":
            return
        amap = {k.lower(): (v or "").strip() for k, v in attrs if k}
        rels = amap.get("rel", "").lower().split()
        if "alternate" in rels and amap.get("hreflang") and amap.get("href"):
            self.alternates.append({"lang": amap["hreflang"], "url": amap["href"]})

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)


def validate_bcp47_tag(tag: str) -> dict[str, Any]:
    """Validate and canonicalize an hreflang BCP 47 tag."""
    if not isinstance(tag, str) or not tag.strip():
        raise ValueError("tag must be a non-empty string")
    raw = tag.strip()
    if raw.lower() == "x-default":
        return {"raw": raw, "valid": True, "normalized": "x-default", "language": None, "script": None, "region": None}
    m = _TAG_RE.match(raw)
    if not m:
        return {"raw": raw, "valid": False, "normalized": None, "error": "Invalid BCP 47 hreflang format (use e.g. 'en', 'en-US', 'zh-Hans', 'zh-Hans-CN', or 'x-default')"}
    lang, script, region = m.groups()
    parts = [lang.lower()]
    norm_script = script.capitalize() if script else None
    norm_region = region.upper() if region else None
    if norm_script:
        parts.append(norm_script)
    if norm_region:
        parts.append(norm_region)
    return {
        "raw": raw,
        "valid": True,
        "normalized": "-".join(parts),
        "language": lang.lower(),
        "script": norm_script,
        "region": norm_region,
    }


def extract_hreflang_from_html(html: str) -> dict[str, Any]:
    """Extract hreflang alternate link tags from raw HTML."""
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _HreflangParser()
    parser.feed(html)
    parser.close()
    return {
        "alternate_count": len(parser.alternates),
        "alternates": parser.alternates,
    }


def _norm_url(url: str) -> str:
    return url.strip().rstrip("/")


def audit_hreflang_cluster(pages: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Audit a multi-page hreflang map for reciprocal links, duplicates, self-refs, and x-default."""
    if not isinstance(pages, dict) or not pages:
        raise ValueError("pages must be a non-empty object mapping URL -> list of {lang, url}")
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    norm_pages: dict[str, list[dict[str, str]]] = {}

    for page_url, alts in pages.items():
        p_norm = _norm_url(str(page_url))
        if not isinstance(alts, list):
            errors.append({"code": "invalid_alternates", "page": p_norm, "message": "Alternates must be a list"})
            continue
        lang_counts: Counter[str] = Counter()
        norm_list: list[dict[str, str]] = []
        has_self = False
        has_xdef = False

        for alt in alts:
            lang_raw = str(alt.get("lang", alt.get("hreflang", ""))).strip()
            href_raw = str(alt.get("url", alt.get("href", ""))).strip()
            tag_info = validate_bcp47_tag(lang_raw) if lang_raw else {"valid": False, "normalized": None}
            if not tag_info["valid"]:
                errors.append({"code": "invalid_bcp47", "page": p_norm, "message": f"Invalid hreflang tag '{lang_raw}'"})
                continue
            norm_lang = tag_info["normalized"]
            lang_counts[norm_lang] += 1
            if norm_lang == "x-default":
                has_xdef = True
            split = urlsplit(href_raw)
            if split.scheme not in ("http", "https") or not split.netloc:
                errors.append({"code": "invalid_url", "page": p_norm, "message": f"Alternate URL must be absolute http(s): '{href_raw}'"})
                continue
            if split.scheme != "https":
                warnings.append({"code": "non_https_url", "page": p_norm, "message": f"Prefer HTTPS for alternate '{href_raw}'"})
            h_norm = _norm_url(href_raw)
            if h_norm == p_norm:
                has_self = True
            norm_list.append({"lang": norm_lang, "url": h_norm})

        for lk, cnt in sorted(lang_counts.items()):
            if cnt > 1:
                errors.append({"code": "duplicate_hreflang", "page": p_norm, "message": f"Duplicate hreflang '{lk}' ({cnt}x)"})
        if not has_self:
            errors.append({"code": "missing_self_reference", "page": p_norm, "message": f"Page '{p_norm}' does not reference itself"})
        if not has_xdef:
            warnings.append({"code": "missing_x_default", "page": p_norm, "message": "Missing 'x-default' fallback alternate"})
        norm_pages[p_norm] = norm_list

    # Reciprocal check across all declared pairs in cluster
    reciprocal_ok = 0
    reciprocal_missing = 0
    for src_url, alts in norm_pages.items():
        for alt in alts:
            tgt_url = alt["url"]
            if tgt_url == src_url:
                continue
            if tgt_url not in norm_pages:
                warnings.append({"code": "external_unverified_target", "page": src_url, "message": f"Target '{tgt_url}' not present in cluster map for return-tag check"})
                continue
            peer_urls = {a["url"] for a in norm_pages[tgt_url]}
            if src_url in peer_urls:
                reciprocal_ok += 1
            else:
                reciprocal_missing += 1
                errors.append({"code": "missing_return_tag", "page": src_url, "message": f"'{tgt_url}' does not link back to '{src_url}'"})

    score = max(0, 100 - len(errors) * 18 - len(warnings) * 5)
    verdict = "invalid" if errors else "warning" if warnings else "valid"
    return {
        "page_count": len(norm_pages),
        "reciprocal_ok_pairs": reciprocal_ok,
        "reciprocal_missing_pairs": reciprocal_missing,
        "verdict": verdict,
        "score": score,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def generate_sitemap_hreflang_xml(alternates: list[dict[str, Any]], lastmod: str | None = None) -> dict[str, Any]:
    """Generate an XML sitemap <urlset> snippet with xhtml:link alternates."""
    if not isinstance(alternates, list) or not alternates:
        raise ValueError("alternates must be a non-empty list of {lang, url} objects")
    validated = []
    for alt in alternates:
        info = validate_bcp47_tag(str(alt["lang"]))
        if not info["valid"]:
            raise ValueError(f"Invalid hreflang tag '{alt['lang']}'")
        validated.append({"lang": info["normalized"], "url": str(alt["url"]).strip()})

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<urlset xmlns="{_SITEMAP_NS}" xmlns:xhtml="{_XHTML_NS}">',
    ]
    for item in validated:
        lines.append("  <url>")
        lines.append(f"    <loc>{html_escape(item['url'])}</loc>")
        if lastmod:
            lines.append(f"    <lastmod>{html_escape(lastmod.strip())}</lastmod>")
        for alt in validated:
            lines.append(f'    <xhtml:link rel="alternate" hreflang="{html_escape(alt["lang"], quote=True)}" href="{html_escape(alt["url"], quote=True)}" />')
        lines.append("  </url>")
    lines.append("</urlset>")
    xml_out = "\n".join(lines) + "\n"
    return {
        "url_count": len(validated),
        "xml": xml_out,
    }


def generate_html_hreflang_tags(alternates: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate HTML <link rel='alternate' hreflang='...'> tags."""
    if not isinstance(alternates, list) or not alternates:
        raise ValueError("alternates must be a non-empty list of {lang, url} objects")
    lines = []
    for alt in alternates:
        info = validate_bcp47_tag(str(alt["lang"]))
        if not info["valid"]:
            raise ValueError(f"Invalid hreflang tag '{alt['lang']}'")
        lines.append(f'<link rel="alternate" hreflang="{html_escape(info["normalized"], quote=True)}" href="{html_escape(str(alt["url"]).strip(), quote=True)}" />')
    return {
        "tag_count": len(lines),
        "html_tags": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_bcp47_tag":
            res = validate_bcp47_tag(args["tag"])
        elif tool_name == "extract_hreflang_from_html":
            res = extract_hreflang_from_html(args["html"])
        elif tool_name == "audit_hreflang_cluster":
            res = audit_hreflang_cluster(args["pages"])
        elif tool_name == "generate_sitemap_hreflang_xml":
            res = generate_sitemap_hreflang_xml(args["alternates"], lastmod=args.get("lastmod"))
        elif tool_name == "generate_html_hreflang_tags":
            res = generate_html_hreflang_tags(args["alternates"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline international SEO hreflang lab")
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
