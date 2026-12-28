"""HTML Head Meta, OpenGraph & Card Linter (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-html-meta-seo-qa"

VALID_TWITTER_CARDS = {"summary", "summary_large_image", "app", "player"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_head_metadata",
        "description": (
            "Extract HTML head metadata including lang, title, charset, viewport, canonical "
            "URL, standard meta tags, OpenGraph og:*, and twitter:* card tags."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML document or head snippet."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_meta_seo",
        "description": (
            "Audit HTML head tags for title/description length bounds, viewport, canonical "
            "link, duplicate tags, OpenGraph, and social card completeness."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML document or head snippet."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "preview_social_cards",
        "description": (
            "Build character-limited search snippet and social share card previews with "
            "truncation flags derived from HTML head tags."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML document or head snippet."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "generate_meta_head_html",
        "description": (
            "Generate a complete, clean HTML head metadata snippet containing charset, "
            "viewport, title, description, canonical, OpenGraph, and card tags."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Page title."},
                "description": {"type": "string", "description": "Meta description."},
                "url": {"type": "string", "description": "Canonical page URL."},
                "image": {"type": "string", "description": "Optional OpenGraph preview image URL."},
                "site_name": {"type": "string", "description": "Optional site name."},
                "card_type": {
                    "type": "string",
                    "enum": ["summary", "summary_large_image"],
                    "description": "Social card layout type.",
                },
            },
            "required": ["title", "description", "url"],
        },
    },
]


class _HeadParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lang = ""
        self.in_title = False
        self.titles: list[str] = []
        self._cur_title: list[str] = []
        self.charset = ""
        self.canonicals: list[str] = []
        self.meta_name: dict[str, list[str]] = {}
        self.meta_prop: dict[str, list[str]] = {}
        self.robots = ""
        self.icons: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): ("" if v is None else str(v).strip()) for k, v in attrs}
        if t == "html" and amap.get("lang"):
            self.lang = amap["lang"]
        elif t == "title":
            self.in_title = True
            self._cur_title = []
        elif t == "meta":
            if amap.get("charset"):
                self.charset = amap["charset"].lower()
            http_eq = amap.get("http-equiv", "").lower()
            if http_eq == "content-type" and "charset=" in amap.get("content", "").lower():
                part = amap["content"].lower().split("charset=", 1)[1].split(";", 1)[0].strip()
                self.charset = self.charset or part
            name = amap.get("name", "").lower()
            prop = amap.get("property", "").lower()
            content = amap.get("content", "")
            if name:
                self.meta_name.setdefault(name, []).append(content)
                if name == "robots":
                    self.robots = content.lower()
            if prop:
                self.meta_prop.setdefault(prop, []).append(content)
        elif t == "link":
            rel_tokens = set(amap.get("rel", "").lower().split())
            href = amap.get("href", "")
            if "canonical" in rel_tokens and href:
                self.canonicals.append(href)
            if "icon" in rel_tokens and href:
                self.icons.append(href)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title" and self.in_title:
            self.in_title = False
            self.titles.append(" ".join("".join(self._cur_title).split()))

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self._cur_title.append(data)


def _truncate(text: str, limit: int) -> tuple[str, bool]:
    clean = " ".join(str(text or "").split())
    if len(clean) <= limit:
        return clean, False
    return clean[: max(0, limit - 1)].rstrip() + "…", True


def extract_head_metadata(html_markup: str) -> dict[str, Any]:
    """Parse HTML head metadata into structured dictionaries."""
    if not isinstance(html_markup, str):
        raise ValueError("html must be a string.")
    parser = _HeadParser()
    parser.feed(html_markup)
    parser.close()

    og = {k: vals[0] for k, vals in parser.meta_prop.items() if k.startswith("og:")}
    twitter = {
        k: vals[0]
        for k, vals in {**parser.meta_prop, **parser.meta_name}.items()
        if k.startswith("twitter:")
    }
    return {
        "plugin_id": PLUGIN_ID,
        "lang": parser.lang,
        "charset": parser.charset,
        "title": parser.titles[0] if parser.titles else "",
        "title_count": len(parser.titles),
        "description": parser.meta_name.get("description", [""])[0],
        "description_count": len(parser.meta_name.get("description", [])),
        "viewport": parser.meta_name.get("viewport", [""])[0],
        "canonical": parser.canonicals[0] if parser.canonicals else "",
        "canonical_count": len(parser.canonicals),
        "robots": parser.robots,
        "has_favicon": bool(parser.icons),
        "og": og,
        "twitter": twitter,
    }


def _issue(rule: str, severity: str, message: str, fix: str) -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "message": message, "fix": fix}


def audit_meta_seo(html_markup: str) -> dict[str, Any]:
    """Audit HTML head metadata for SEO, OpenGraph, and card best practices."""
    meta = extract_head_metadata(html_markup)
    issues: list[dict[str, Any]] = []

    if not meta["lang"]:
        issues.append(_issue("missing-html-lang", "warning", "<html> is missing a lang attribute.", "Add lang='en' (or appropriate BCP 47 tag)."))
    if not meta["charset"]:
        issues.append(_issue("missing-charset", "error", "Missing <meta charset='utf-8'> declaration.", "Place <meta charset='utf-8'> first inside <head>."))
    if not meta["viewport"]:
        issues.append(_issue("missing-viewport", "error", "Missing responsive viewport meta tag.", "Add <meta name='viewport' content='width=device-width, initial-scale=1'>."))
    elif "user-scalable=no" in meta["viewport"].replace(" ", "").lower():
        issues.append(_issue("viewport-blocks-zoom", "error", "Viewport disables pinch-to-zoom (WCAG 1.4.4 violation).", "Remove user-scalable=no and maximum-scale=1."))

    title = meta["title"]
    if not title:
        issues.append(_issue("missing-title", "error", "Missing or empty <title> element.", "Add a concise, unique <title> (30–60 characters)."))
    else:
        if meta["title_count"] > 1:
            issues.append(_issue("duplicate-title", "error", f"Found {meta['title_count']} <title> tags.", "Keep exactly one <title> per document."))
        if len(title) < 15:
            issues.append(_issue("title-too-short", "warning", f"Title is only {len(title)} characters.", "Aim for 30–60 descriptive characters."))
        elif len(title) > 60:
            issues.append(_issue("title-too-long", "warning", f"Title length ({len(title)}) exceeds 60 characters and may truncate.", "Tighten title to <= 60 characters."))

    desc = meta["description"]
    if not desc:
        issues.append(_issue("missing-description", "error", "Missing <meta name='description'>.", "Add a clear summary of 70–160 characters."))
    else:
        if meta["description_count"] > 1:
            issues.append(_issue("duplicate-description", "warning", f"Found {meta['description_count']} description meta tags.", "Keep only one meta description."))
        if len(desc) < 50:
            issues.append(_issue("description-too-short", "warning", f"Meta description is only {len(desc)} characters.", "Expand to 70–160 informative characters."))
        elif len(desc) > 160:
            issues.append(_issue("description-too-long", "warning", f"Meta description ({len(desc)}) exceeds 160 characters.", "Shorten to <= 160 characters."))

    canonical = meta["canonical"]
    if not canonical:
        issues.append(_issue("missing-canonical", "warning", "Missing <link rel='canonical'>.", "Add an absolute HTTPS canonical URL."))
    else:
        if meta["canonical_count"] > 1:
            issues.append(_issue("duplicate-canonical", "error", f"Found {meta['canonical_count']} canonical links.", "Keep exactly one canonical link."))
        if not canonical.startswith("https://"):
            issues.append(_issue("canonical-not-https", "warning", f"Canonical URL '{canonical}' is not an absolute HTTPS URL.", "Use a full https:// canonical URL."))

    og = meta["og"]
    for req in ("og:title", "og:description", "og:image", "og:url", "og:type"):
        if not og.get(req):
            issues.append(_issue(f"missing-{req.replace(':', '-')}", "warning", f"Missing OpenGraph tag '{req}'.", f"Add <meta property='{req}' content='...'>."))
    og_img = og.get("og:image", "")
    if og_img and not og_img.startswith("https://"):
        issues.append(_issue("og-image-not-https", "warning", f"og:image '{og_img}' should be an absolute HTTPS URL.", "Host preview images over HTTPS with 1200x630 dimensions."))

    tw = meta["twitter"]
    card = tw.get("twitter:card", "").lower()
    if not card:
        issues.append(_issue("missing-twitter-card", "warning", "Missing twitter:card meta tag.", "Add <meta name='twitter:card' content='summary_large_image'>."))
    elif card not in VALID_TWITTER_CARDS:
        issues.append(_issue("invalid-twitter-card", "error", f"Invalid twitter:card value '{card}'.", "Use 'summary', 'summary_large_image', 'app', or 'player'."))

    if "noindex" in meta["robots"]:
        issues.append(_issue("robots-noindex", "warning", "Page sets robots noindex directive.", "Verify noindex is intentional for production pages."))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = round(max(0.0, 100.0 - errors * 16 - warnings * 4), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "errors": errors,
            "warnings": warnings,
            "score": score,
            "passed": errors == 0,
        },
        "metadata": meta,
        "issues": issues,
    }


def preview_social_cards(html_markup: str) -> dict[str, Any]:
    """Generate search-snippet and social share card previews."""
    meta = extract_head_metadata(html_markup)
    serp_t, serp_t_cut = _truncate(meta["title"], 60)
    serp_d, serp_d_cut = _truncate(meta["description"], 160)
    raw_og_t = meta["og"].get("og:title") or meta["title"]
    raw_og_d = meta["og"].get("og:description") or meta["description"]
    og_t, og_t_cut = _truncate(raw_og_t, 70)
    og_d, og_d_cut = _truncate(raw_og_d, 140)
    tw_t, tw_t_cut = _truncate(meta["twitter"].get("twitter:title") or raw_og_t, 70)
    tw_d, tw_d_cut = _truncate(meta["twitter"].get("twitter:description") or raw_og_d, 125)
    return {
        "plugin_id": PLUGIN_ID,
        "search_snippet": {
            "title": serp_t,
            "title_truncated": serp_t_cut,
            "description": serp_d,
            "description_truncated": serp_d_cut,
            "url": meta["canonical"],
        },
        "opengraph_card": {
            "title": og_t,
            "title_truncated": og_t_cut,
            "description": og_d,
            "description_truncated": og_d_cut,
            "image": meta["og"].get("og:image", ""),
            "url": meta["og"].get("og:url") or meta["canonical"],
        },
        "social_card": {
            "card": meta["twitter"].get("twitter:card", "summary"),
            "title": tw_t,
            "title_truncated": tw_t_cut,
            "description": tw_d,
            "description_truncated": tw_d_cut,
        },
    }


def generate_meta_head_html(
    title: str,
    description: str,
    url: str,
    image: str = "",
    site_name: str = "",
    card_type: str = "summary_large_image",
) -> dict[str, Any]:
    """Generate a clean complete HTML head metadata block."""
    if not title.strip() or not description.strip() or not url.strip():
        raise ValueError("title, description, and url are required non-empty strings.")
    if card_type not in VALID_TWITTER_CARDS:
        raise ValueError(f"card_type must be one of {sorted(VALID_TWITTER_CARDS)}.")

    et = html.escape(title.strip())
    ed = html.escape(description.strip())
    eu = html.escape(url.strip())
    lines = [
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{et}</title>",
        f'<meta name="description" content="{ed}">',
        f'<link rel="canonical" href="{eu}">',
        '<meta property="og:type" content="website">',
        f'<meta property="og:title" content="{et}">',
        f'<meta property="og:description" content="{ed}">',
        f'<meta property="og:url" content="{eu}">',
    ]
    if site_name.strip():
        lines.append(f'<meta property="og:site_name" content="{html.escape(site_name.strip())}">')
    if image.strip():
        ei = html.escape(image.strip())
        lines.append(f'<meta property="og:image" content="{ei}">')
        lines.append(f'<meta name="twitter:image" content="{ei}">')
    lines.extend([
        f'<meta name="twitter:card" content="{card_type}">',
        f'<meta name="twitter:title" content="{et}">',
        f'<meta name="twitter:description" content="{ed}">',
    ])
    return {
        "plugin_id": PLUGIN_ID,
        "html": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "extract_head_metadata":
        return extract_head_metadata(args.get("html", ""))
    if name == "audit_meta_seo":
        return audit_meta_seo(args.get("html", ""))
    if name == "preview_social_cards":
        return preview_social_cards(args.get("html", ""))
    if name == "generate_meta_head_html":
        return generate_meta_head_html(
            title=str(args.get("title", "")),
            description=str(args.get("description", "")),
            url=str(args.get("url", "")),
            image=str(args.get("image", "")),
            site_name=str(args.get("site_name", "")),
            card_type=str(args.get("card_type", "summary_large_image")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="HTML Head Meta, OpenGraph & Card Linter CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        print(json.dumps(handle_tool_call(parsed.tool, payload), ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
