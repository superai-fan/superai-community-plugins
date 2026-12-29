"""HTML SEO, OpenGraph, Twitter Card, JSON-LD, heading, and image-alt auditor."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-seo-meta-inspector"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_seo",
        "description": "Audit HTML SEO, OpenGraph, Twitter Card, JSON-LD, headings, and image alt coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML page to audit."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "check_headings",
        "description": "Check h1-h6 heading hierarchy for missing/multiple h1, empty headings, and skipped levels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_images",
        "description": "Score image alt coverage and report missing alt/width/height attributes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "parse_json_ld",
        "description": "Extract and validate <script type='application/ld+json'> structured data blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
]


class _SEOParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lang = ""
        self.charset = ""
        self.title_parts: list[str] = []
        self._in_title = False
        self.meta: dict[str, str] = {}
        self.opengraph: dict[str, str] = {}
        self.twitter: dict[str, str] = {}
        self.canonical = ""
        self.headings: list[dict[str, Any]] = []
        self._cur_heading_level: int | None = None
        self._cur_heading_parts: list[str] = []
        self.images: list[dict[str, Any]] = []
        self.json_ld_raw: list[str] = []
        self._in_json_ld = False
        self._json_ld_parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attrs = {k.lower(): (v if v is not None else "") for k, v in attrs_list}
        has_alt = any(k.lower() == "alt" for k, _ in attrs_list)

        if t == "script":
            stype = attrs.get("type", "").lower().strip()
            if stype == "application/ld+json":
                self._in_json_ld = True
                self._json_ld_parts = []
            else:
                self._skip_depth += 1
            return
        if t in {"style", "noscript"}:
            self._skip_depth += 1
            return
        if self._skip_depth or self._in_json_ld:
            return

        if t == "html" and not self.lang:
            self.lang = attrs.get("lang", "").strip()
        elif t == "title":
            self._in_title = True
        elif t == "meta":
            if attrs.get("charset"):
                self.charset = attrs["charset"].strip()
            name = attrs.get("name", "").lower().strip()
            prop = attrs.get("property", "").lower().strip()
            content = attrs.get("content", "").strip()
            if name and content:
                if name.startswith("twitter:"):
                    self.twitter[name] = content
                else:
                    self.meta[name] = content
            if prop and content:
                if prop.startswith("og:"):
                    self.opengraph[prop] = content
                elif prop.startswith("twitter:"):
                    self.twitter[prop] = content
        elif t == "link":
            rels = attrs.get("rel", "").lower().split()
            if "canonical" in rels and attrs.get("href"):
                self.canonical = attrs["href"].strip()
        elif t in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._cur_heading_level = int(t[1])
            self._cur_heading_parts = []
        elif t == "img":
            self.images.append({
                "src": attrs.get("src", "").strip(),
                "has_alt": has_alt,
                "alt": attrs.get("alt", "").strip(),
                "has_dimensions": bool(attrs.get("width") and attrs.get("height")),
                "loading": attrs.get("loading", "").lower().strip(),
            })

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "script":
            if self._in_json_ld:
                self.json_ld_raw.append("".join(self._json_ld_parts).strip())
                self._in_json_ld = False
                self._json_ld_parts = []
            elif self._skip_depth:
                self._skip_depth -= 1
            return
        if t in {"style", "noscript"} and self._skip_depth:
            self._skip_depth -= 1
            return
        if t == "title":
            self._in_title = False
        elif t in {"h1", "h2", "h3", "h4", "h5", "h6"} and self._cur_heading_level == int(t[1]):
            text = re.sub(r"\s+", " ", "".join(self._cur_heading_parts)).strip()
            self.headings.append({"level": self._cur_heading_level, "text": text})
            self._cur_heading_level = None
            self._cur_heading_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_json_ld:
            self._json_ld_parts.append(data)
            return
        if self._skip_depth:
            return
        if self._in_title:
            self.title_parts.append(data)
        if self._cur_heading_level is not None:
            self._cur_heading_parts.append(data)


def _parse_html(raw_html: str) -> _SEOParser:
    parser = _SEOParser()
    parser.feed(raw_html)
    parser.close()
    return parser


def _analyze_headings(headings: list[dict[str, Any]]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    h1_count = sum(1 for h in headings if h["level"] == 1)
    if h1_count == 0:
        issues.append({"severity": "critical", "code": "missing_h1", "message": "Page is missing an <h1> heading."})
    elif h1_count > 1:
        issues.append({"severity": "warning", "code": "multiple_h1", "message": f"Found {h1_count} <h1> headings; prefer one main <h1>."})

    prev_level = 0
    for h in headings:
        if not h["text"]:
            issues.append({"severity": "warning", "code": "empty_heading", "message": f"Empty <h{h['level']}> heading detected."})
        if prev_level and h["level"] > prev_level + 1:
            issues.append({
                "severity": "warning",
                "code": "skipped_heading_level",
                "message": f"Heading jumped from <h{prev_level}> to <h{h['level']}>.",
            })
        prev_level = h["level"]

    return {
        "headings": headings,
        "h1_count": h1_count,
        "total_headings": len(headings),
        "issue_count": len(issues),
        "issues": issues,
    }


def _analyze_images(images: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(images)
    missing_alt = sum(1 for img in images if not img["has_alt"])
    decorative = sum(1 for img in images if img["has_alt"] and not img["alt"])
    descriptive = sum(1 for img in images if img["has_alt"] and img["alt"])
    missing_dims = sum(1 for img in images if not img["has_dimensions"])
    coverage = 100.0 if total == 0 else round(((total - missing_alt) / total) * 100.0, 2)
    return {
        "total_images": total,
        "descriptive_alt": descriptive,
        "decorative_alt": decorative,
        "missing_alt": missing_alt,
        "missing_dimensions": missing_dims,
        "alt_coverage_percent": coverage,
        "missing_alt_sources": [img["src"] for img in images if not img["has_alt"]],
    }


def _analyze_json_ld(raw_blocks: list[str]) -> dict[str, Any]:
    valid_blocks: list[dict[str, Any]] = []
    errors: list[str] = []
    types: list[str] = []
    for idx, raw in enumerate(raw_blocks):
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as exc:
            errors.append(f"JSON-LD block {idx} invalid JSON: {exc.msg}")
            continue
        items = obj if isinstance(obj, list) else [obj]
        for item in items:
            if isinstance(item, dict):
                valid_blocks.append(item)
                t = item.get("@type")
                if isinstance(t, str):
                    types.append(t)
                elif isinstance(t, list):
                    types.extend(str(x) for x in t)
            else:
                errors.append(f"JSON-LD block {idx} contains non-object entry.")
    return {
        "block_count": len(raw_blocks),
        "valid_count": len(valid_blocks),
        "types": sorted(set(types)),
        "errors": errors,
        "items": valid_blocks,
    }


def inspect_seo(raw_html: str) -> dict[str, Any]:
    p = _parse_html(raw_html)
    title = re.sub(r"\s+", " ", "".join(p.title_parts)).strip()
    description = p.meta.get("description", "")
    headings_res = _analyze_headings(p.headings)
    images_res = _analyze_images(p.images)
    ld_res = _analyze_json_ld(p.json_ld_raw)

    issues: list[dict[str, str]] = list(headings_res["issues"])
    score = 100

    def add_issue(severity: str, code: str, message: str, penalty: int) -> None:
        nonlocal score
        issues.append({"severity": severity, "code": code, "message": message})
        score -= penalty

    if not title:
        add_issue("critical", "missing_title", "Add a descriptive <title> tag (30-60 characters).", 20)
    elif len(title) < 30 or len(title) > 60:
        add_issue("warning", "title_length", f"Title length is {len(title)} chars; recommended 30-60.", 5)

    if not description:
        add_issue("critical", "missing_description", "Add a <meta name='description'> tag (70-160 characters).", 15)
    elif len(description) < 70 or len(description) > 160:
        add_issue("warning", "description_length", f"Description length is {len(description)} chars; recommended 70-160.", 5)

    if not p.canonical:
        add_issue("warning", "missing_canonical", "Add a <link rel='canonical'> URL to prevent duplicate indexing.", 5)
    if not p.lang:
        add_issue("warning", "missing_lang", "Specify the document language via <html lang='...'>.", 5)
    if "viewport" not in p.meta:
        add_issue("warning", "missing_viewport", "Add a responsive viewport meta tag for mobile friendliness.", 5)
    if not p.charset:
        add_issue("info", "missing_charset", "Declare <meta charset='utf-8'> early in <head>.", 2)

    missing_og = [k for k in ("og:title", "og:description", "og:image") if k not in p.opengraph]
    if missing_og:
        add_issue("warning", "incomplete_opengraph", f"Missing OpenGraph tags: {', '.join(missing_og)}.", 5)
    if "twitter:card" not in p.twitter:
        add_issue("info", "missing_twitter_card", "Add <meta name='twitter:card'> for rich link previews.", 3)

    if ld_res["errors"]:
        add_issue("warning", "invalid_json_ld", f"{len(ld_res['errors'])} JSON-LD block(s) failed validation.", 5)
    elif ld_res["block_count"] == 0:
        add_issue("info", "missing_json_ld", "Consider adding JSON-LD structured data for search enhancements.", 3)

    if images_res["missing_alt"] > 0:
        add_issue("warning", "missing_image_alt", f"{images_res['missing_alt']} image(s) missing alt attribute.", 10)
    for h_issue in headings_res["issues"]:
        score -= 10 if h_issue["severity"] == "critical" else 3

    robots = p.meta.get("robots", "")
    if "noindex" in robots.lower():
        issues.append({"severity": "info", "code": "noindex_present", "message": "Page declares robots noindex directive."})

    score = max(0, min(100, score))
    return {
        "score": score,
        "meta": {
            "title": title,
            "title_length": len(title),
            "description": description,
            "description_length": len(description),
            "canonical": p.canonical,
            "lang": p.lang,
            "charset": p.charset,
            "robots": robots,
            "viewport": p.meta.get("viewport", ""),
        },
        "opengraph": p.opengraph,
        "twitter": p.twitter,
        "json_ld": {k: v for k, v in ld_res.items() if k != "items"},
        "headings": headings_res,
        "images": images_res,
        "issues": issues,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    raw_html = args.get("html")
    if not isinstance(raw_html, str):
        return {"ok": False, "error": "Argument 'html' must be a string."}

    if tool_name == "inspect_seo":
        return {"ok": True, "result": inspect_seo(raw_html)}
    if tool_name == "check_headings":
        return {"ok": True, "result": _analyze_headings(_parse_html(raw_html).headings)}
    if tool_name == "audit_images":
        return {"ok": True, "result": _analyze_images(_parse_html(raw_html).images)}
    if tool_name == "parse_json_ld":
        return {"ok": True, "result": _analyze_json_ld(_parse_html(raw_html).json_ld_raw)}
    return {"ok": False, "error": f"Unknown tool: {tool_name}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SEO Meta Inspector MCP tool")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help(sys.stderr)
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 1
    res = handle_tool(args.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
