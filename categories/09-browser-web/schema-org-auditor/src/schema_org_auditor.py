"""Pure-stdlib HTML structured data (JSON-LD & OpenGraph/Twitter) extractor and auditor."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-schema-org-auditor"

_SCHEMA_CONTEXT = "https://schema.org"
_TYPE_ALIASES: dict[str, str] = {
    "BlogPosting": "Article",
    "NewsArticle": "Article",
    "TechArticle": "Article",
    "LocalBusiness": "Organization",
    "Corporation": "Organization",
    "WebApplication": "SoftwareApplication",
    "MobileApplication": "SoftwareApplication",
}

_SCHEMA_RULES: dict[str, dict[str, tuple[str, ...]]] = {
    "Article": {
        "required": ("headline", "author", "datePublished"),
        "recommended": ("image", "dateModified", "publisher", "description", "mainEntityOfPage"),
    },
    "Product": {
        "required": ("name", "offers"),
        "recommended": ("image", "description", "brand", "sku", "aggregateRating", "review"),
    },
    "FAQPage": {
        "required": ("mainEntity",),
        "recommended": ("name", "description"),
    },
    "Organization": {
        "required": ("name", "url"),
        "recommended": ("logo", "sameAs", "contactPoint", "description"),
    },
    "BreadcrumbList": {
        "required": ("itemListElement",),
        "recommended": ("name",),
    },
    "SoftwareApplication": {
        "required": ("name", "applicationCategory", "operatingSystem"),
        "recommended": ("offers", "aggregateRating", "softwareVersion", "description", "url"),
    },
}

_OG_REQUIRED: tuple[str, ...] = ("og:title", "og:description", "og:image", "og:url", "og:type")
_TWITTER_REQUIRED: tuple[str, ...] = ("twitter:card", "twitter:title", "twitter:description", "twitter:image")
_VALID_TWITTER_CARDS: frozenset[str] = frozenset({"summary", "summary_large_image", "app", "player"})
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_structured_data",
        "description": "Extract JSON-LD script blocks, OpenGraph/Twitter meta tags, title, canonical, and robots metadata from HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML document string."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "validate_json_ld",
        "description": "Validate JSON-LD nodes against required and recommended rich-result schema properties.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"description": "JSON-LD object, list of objects, or raw JSON string."},
            },
            "required": ["items"],
        },
    },
    {
        "name": "audit_social_meta",
        "description": "Audit OpenGraph, Twitter Card, title, meta description, canonical URL, and robots directives from HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML document string."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_html_seo",
        "description": "Run a full structured data and social meta audit on HTML and return a 0-100 rich-result readiness score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML document string."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "generate_json_ld",
        "description": "Build and validate a JSON-LD object and script snippet for a supported Schema.org type.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema_type": {
                    "type": "string",
                    "enum": ["Article", "Product", "FAQPage", "Organization", "BreadcrumbList", "SoftwareApplication"],
                },
                "data": {"type": "object", "description": "Schema properties to include."},
            },
            "required": ["schema_type", "data"],
        },
    },
]


class _StructuredDataParser(HTMLParser):
    """Lightweight stdlib HTML parser for JSON-LD scripts and SEO meta tags."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.json_ld_raw: list[str] = []
        self.meta_tags: list[dict[str, str]] = []
        self.canonicals: list[str] = []
        self.title_parts: list[str] = []
        self._in_json_ld = False
        self._in_title = False
        self._script_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower_tag = tag.lower()
        attr_map = {k.lower(): (v or "").strip() for k, v in attrs if k}
        if lower_tag == "script":
            stype = attr_map.get("type", "").split(";", 1)[0].strip().lower()
            if stype == "application/ld+json":
                self._in_json_ld = True
                self._script_buf = []
        elif lower_tag == "meta":
            self.meta_tags.append(attr_map)
        elif lower_tag == "link":
            rels = attr_map.get("rel", "").lower().split()
            if "canonical" in rels and attr_map.get("href"):
                self.canonicals.append(attr_map["href"])
        elif lower_tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        lower_tag = tag.lower()
        if lower_tag == "script" and self._in_json_ld:
            self.json_ld_raw.append("".join(self._script_buf).strip())
            self._in_json_ld = False
            self._script_buf = []
        elif lower_tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_json_ld:
            self._script_buf.append(data)
        elif self._in_title:
            self.title_parts.append(data)


def _is_present(value: Any) -> bool:
    """Return True if a JSON-LD property value is non-empty."""
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return True


def _is_valid_url(url: str) -> bool:
    """Check whether a string looks like an absolute http(s) URL."""
    split = urlsplit(str(url).strip())
    return split.scheme in ("http", "https") and bool(split.netloc)


def _is_valid_iso_date(value: Any) -> bool:
    """Validate an ISO-8601 date or datetime string."""
    if not isinstance(value, str) or not _ISO_DATE_RE.match(value.strip()):
        return False
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        datetime.fromisoformat(raw)
        return True
    except ValueError:
        return False


def _flatten_nodes(payload: Any) -> list[dict[str, Any]]:
    """Expand top-level JSON-LD objects, lists, and @graph arrays into flat dict nodes."""
    nodes: list[dict[str, Any]] = []
    if isinstance(payload, list):
        for elem in payload:
            nodes.extend(_flatten_nodes(elem))
    elif isinstance(payload, dict):
        if isinstance(payload.get("@graph"), list):
            ctx = payload.get("@context")
            for sub in payload["@graph"]:
                if isinstance(sub, dict):
                    copied = dict(sub)
                    if ctx and "@context" not in copied:
                        copied["@context"] = ctx
                    nodes.append(copied)
        else:
            nodes.append(payload)
    return nodes


def _extract_meta_dict(meta_tags: list[dict[str, str]]) -> tuple[dict[str, str], dict[str, str], dict[str, str], list[str]]:
    """Split raw meta tags into OpenGraph, Twitter, standard dicts, and duplicate keys."""
    og: dict[str, str] = {}
    twitter: dict[str, str] = {}
    standard: dict[str, str] = {}
    key_counts: Counter[str] = Counter()

    for tag in meta_tags:
        content = tag.get("content", "")
        prop = tag.get("property", "").lower()
        name = tag.get("name", "").lower()
        if prop.startswith("og:"):
            key_counts[prop] += 1
            og[prop] = content
        elif name.startswith("twitter:") or prop.startswith("twitter:"):
            tkey = name if name.startswith("twitter:") else prop
            key_counts[tkey] += 1
            twitter[tkey] = content
        elif name:
            key_counts[name] += 1
            standard[name] = content

    duplicates = sorted(k for k, c in key_counts.items() if c > 1)
    return og, twitter, standard, duplicates


def extract_structured_data(html: str) -> dict[str, Any]:
    """Extract JSON-LD blocks, parse errors, and SEO/social meta tags from HTML."""
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _StructuredDataParser()
    parser.feed(html)
    parser.close()

    json_ld_nodes: list[dict[str, Any]] = []
    parse_errors: list[dict[str, Any]] = []
    for idx, raw_block in enumerate(parser.json_ld_raw):
        if not raw_block:
            parse_errors.append({"block_index": idx, "error": "Empty JSON-LD script block", "snippet": ""})
            continue
        try:
            decoded = json.loads(raw_block)
        except json.JSONDecodeError as exc:
            parse_errors.append({
                "block_index": idx,
                "error": f"Malformed JSON-LD: {exc.msg} (line {exc.lineno}, col {exc.colno})",
                "snippet": raw_block[:120],
            })
            continue
        json_ld_nodes.extend(_flatten_nodes(decoded))

    og, twitter, standard, duplicates = _extract_meta_dict(parser.meta_tags)
    title = "".join(parser.title_parts).strip()

    return {
        "title": title,
        "canonicals": parser.canonicals,
        "json_ld_block_count": len(parser.json_ld_raw),
        "json_ld_nodes": json_ld_nodes,
        "json_ld_errors": parse_errors,
        "opengraph": og,
        "twitter": twitter,
        "meta_standard": standard,
        "duplicate_meta_keys": duplicates,
    }


def _check_nested_rules(canonical_type: str, node: dict[str, Any], errors: list[str], warnings: list[str]) -> None:
    """Validate nested properties for rich-result eligibility."""
    if canonical_type == "Article":
        for dfield in ("datePublished", "dateModified"):
            if _is_present(node.get(dfield)) and not _is_valid_iso_date(node[dfield]):
                warnings.append(f"'{dfield}' is not a valid ISO-8601 date string")
        author = node.get("author")
        if isinstance(author, dict) and not _is_present(author.get("name")):
            warnings.append("'author' object is missing 'name'")

    elif canonical_type == "Product":
        offers = node.get("offers")
        offer_list = offers if isinstance(offers, list) else ([offers] if isinstance(offers, dict) else [])
        if _is_present(offers) and not offer_list:
            errors.append("'offers' must be an object or array of Offer objects")
        for idx, off in enumerate(offer_list):
            if not isinstance(off, dict):
                errors.append(f"'offers[{idx}]' must be an object")
                continue
            if not _is_present(off.get("price")) and not _is_present(off.get("lowPrice")):
                errors.append(f"'offers[{idx}]' is missing 'price' or 'lowPrice'")
            if not _is_present(off.get("priceCurrency")):
                errors.append(f"'offers[{idx}]' is missing 'priceCurrency'")

    elif canonical_type == "FAQPage":
        items = node.get("mainEntity")
        if isinstance(items, dict):
            items = [items]
        if not isinstance(items, list) or not items:
            if _is_present(node.get("mainEntity")):
                errors.append("'mainEntity' must be a non-empty list of Question items")
        else:
            for idx, q in enumerate(items):
                if not isinstance(q, dict):
                    errors.append(f"'mainEntity[{idx}]' must be a Question object")
                    continue
                if not _is_present(q.get("name")):
                    errors.append(f"'mainEntity[{idx}]' is missing question text ('name')")
                ans = q.get("acceptedAnswer")
                if not isinstance(ans, dict) or not _is_present(ans.get("text")):
                    errors.append(f"'mainEntity[{idx}].acceptedAnswer' is missing 'text'")

    elif canonical_type == "Organization":
        if _is_present(node.get("url")) and not _is_valid_url(str(node["url"])):
            warnings.append("'url' should be an absolute http(s) URL")

    elif canonical_type == "BreadcrumbList":
        crumbs = node.get("itemListElement")
        if isinstance(crumbs, list):
            for idx, crumb in enumerate(crumbs):
                if not isinstance(crumb, dict):
                    errors.append(f"'itemListElement[{idx}]' must be a ListItem object")
                    continue
                if crumb.get("position") is None:
                    errors.append(f"'itemListElement[{idx}]' is missing 'position'")
                if not _is_present(crumb.get("name")):
                    errors.append(f"'itemListElement[{idx}]' is missing 'name'")
        elif _is_present(crumbs):
            errors.append("'itemListElement' must be an array of ListItem objects")

    elif canonical_type == "SoftwareApplication":
        if _is_present(node.get("offers")):
            off = node["offers"]
            if isinstance(off, dict) and off.get("price") is None:
                warnings.append("'offers' object should specify 'price' (use '0' for free apps)")


def validate_json_ld(items: Any) -> dict[str, Any]:
    """Validate one or more JSON-LD objects for rich-result readiness."""
    if isinstance(items, str):
        try:
            decoded = json.loads(items)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON-LD string: {exc}") from exc
        nodes = _flatten_nodes(decoded)
    elif isinstance(items, (dict, list)):
        nodes = _flatten_nodes(items)
    else:
        raise ValueError("items must be a JSON-LD object, list, or JSON string")

    results: list[dict[str, Any]] = []
    eligible_types: list[str] = []
    total_errors = 0
    total_warnings = 0

    for idx, node in enumerate(nodes):
        raw_type = node.get("@type")
        if isinstance(raw_type, list) and raw_type:
            type_name = str(raw_type[0])
        else:
            type_name = str(raw_type or "").strip()

        errors: list[str] = []
        warnings: list[str] = []
        ctx = str(node.get("@context", "")).lower()
        if "schema.org" not in ctx:
            warnings.append("Missing or non-schema.org '@context'")

        if not type_name:
            errors.append("Missing '@type' property")
            results.append({
                "index": idx,
                "type": "Unknown",
                "canonical_type": None,
                "supported": False,
                "rich_result_eligible": False,
                "errors": errors,
                "warnings": warnings,
                "missing_required": [],
                "missing_recommended": [],
            })
            total_errors += len(errors)
            total_warnings += len(warnings)
            continue

        canonical = _TYPE_ALIASES.get(type_name, type_name)
        spec = _SCHEMA_RULES.get(canonical)
        if spec is None:
            warnings.append(f"Type '{type_name}' is outside the 6 audited rich-result schemas")
            results.append({
                "index": idx,
                "type": type_name,
                "canonical_type": None,
                "supported": False,
                "rich_result_eligible": False,
                "errors": errors,
                "warnings": warnings,
                "missing_required": [],
                "missing_recommended": [],
            })
            total_warnings += len(warnings)
            continue

        missing_req = [prop for prop in spec["required"] if not _is_present(node.get(prop))]
        missing_rec = [prop for prop in spec["recommended"] if not _is_present(node.get(prop))]
        for prop in missing_req:
            errors.append(f"Missing required property '{prop}'")
        _check_nested_rules(canonical, node, errors, warnings)

        eligible = not errors
        if eligible:
            eligible_types.append(canonical)
        total_errors += len(errors)
        total_warnings += len(warnings)
        results.append({
            "index": idx,
            "type": type_name,
            "canonical_type": canonical,
            "supported": True,
            "rich_result_eligible": eligible,
            "errors": errors,
            "warnings": warnings,
            "missing_required": missing_req,
            "missing_recommended": missing_rec,
        })

    return {
        "node_count": len(nodes),
        "error_count": total_errors,
        "warning_count": total_warnings,
        "eligible_types": sorted(set(eligible_types)),
        "nodes": results,
    }


def audit_social_meta(html: str) -> dict[str, Any]:
    """Audit OpenGraph, Twitter Card, title, description, canonical, and robots meta tags."""
    extracted = extract_structured_data(html)
    og = extracted["opengraph"]
    twitter = extracted["twitter"]
    std = extracted["meta_standard"]
    title = extracted["title"]
    canonicals = extracted["canonicals"]

    issues: list[dict[str, str]] = []
    if not title:
        issues.append({"severity": "error", "code": "missing_title", "message": "Missing <title> tag"})
    elif len(title) < 15:
        issues.append({"severity": "warning", "code": "short_title", "message": f"Title is very short ({len(title)} chars; aim 30-60)"})
    elif len(title) > 70:
        issues.append({"severity": "warning", "code": "long_title", "message": f"Title may truncate in search results ({len(title)} chars)"})

    desc = std.get("description", "")
    if not desc:
        issues.append({"severity": "warning", "code": "missing_description", "message": "Missing meta description"})
    elif len(desc) < 50:
        issues.append({"severity": "warning", "code": "short_description", "message": f"Meta description is short ({len(desc)} chars; aim 70-160)"})
    elif len(desc) > 165:
        issues.append({"severity": "warning", "code": "long_description", "message": f"Meta description may truncate ({len(desc)} chars)"})

    if not canonicals:
        issues.append({"severity": "warning", "code": "missing_canonical", "message": "Missing <link rel='canonical'>"})
    elif len(canonicals) > 1:
        issues.append({"severity": "error", "code": "multiple_canonicals", "message": f"Found {len(canonicals)} canonical link tags"})
    elif not _is_valid_url(canonicals[0]):
        issues.append({"severity": "warning", "code": "relative_canonical", "message": f"Canonical URL should be absolute http(s): '{canonicals[0]}'"})

    missing_og = [k for k in _OG_REQUIRED if not _is_present(og.get(k))]
    if missing_og:
        issues.append({"severity": "warning", "code": "missing_og_tags", "message": f"Missing OpenGraph tags: {', '.join(missing_og)}"})
    if _is_present(og.get("og:url")) and not _is_valid_url(og["og:url"]):
        issues.append({"severity": "warning", "code": "invalid_og_url", "message": f"og:url should be absolute http(s): '{og['og:url']}'"})

    missing_tw = [k for k in _TWITTER_REQUIRED if not _is_present(twitter.get(k))]
    if missing_tw:
        issues.append({"severity": "info", "code": "missing_twitter_tags", "message": f"Missing Twitter tags: {', '.join(missing_tw)}"})
    tw_card = twitter.get("twitter:card", "").lower()
    if tw_card and tw_card not in _VALID_TWITTER_CARDS:
        issues.append({"severity": "warning", "code": "invalid_twitter_card", "message": f"Unsupported twitter:card value '{tw_card}'"})

    robots = std.get("robots", "").lower()
    if "noindex" in robots:
        issues.append({"severity": "warning", "code": "robots_noindex", "message": "Meta robots includes 'noindex'; page will not be indexed"})

    for dup_key in extracted["duplicate_meta_keys"]:
        issues.append({"severity": "warning", "code": "duplicate_meta_tag", "message": f"Duplicate meta tag detected for '{dup_key}'"})

    og_score = round(((len(_OG_REQUIRED) - len(missing_og)) / len(_OG_REQUIRED)) * 100)
    tw_score = round(((len(_TWITTER_REQUIRED) - len(missing_tw)) / len(_TWITTER_REQUIRED)) * 100)
    return {
        "title": title,
        "canonical": canonicals[0] if canonicals else None,
        "opengraph_completeness_pct": og_score,
        "twitter_completeness_pct": tw_score,
        "missing_og": missing_og,
        "missing_twitter": missing_tw,
        "robots": robots or None,
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_html_seo(html: str) -> dict[str, Any]:
    """Full HTML structured data & SEO rich-result readiness audit."""
    extracted = extract_structured_data(html)
    jld_report = validate_json_ld(extracted["json_ld_nodes"])
    social = audit_social_meta(html)

    # Weighted score: JSON-LD validity (55 pts), OpenGraph (20 pts), Twitter (10 pts), Core meta (15 pts).
    jld_score = 0
    if extracted["json_ld_nodes"]:
        supported = [n for n in jld_report["nodes"] if n["supported"]]
        if supported:
            eligible_ratio = sum(1 for n in supported if n["rich_result_eligible"]) / len(supported)
            rec_penalties = sum(min(0.2, len(n["missing_recommended"]) * 0.04) for n in supported) / len(supported)
            jld_score = round(max(0.0, 55.0 * (eligible_ratio - rec_penalties)))
        else:
            jld_score = 25
    jld_score = max(0, jld_score - len(extracted["json_ld_errors"]) * 15)

    og_pts = round(social["opengraph_completeness_pct"] * 0.20)
    tw_pts = round(social["twitter_completeness_pct"] * 0.10)
    core_pts = 15
    for issue in social["issues"]:
        if issue["code"] in ("missing_title", "multiple_canonicals"):
            core_pts -= 6
        elif issue["code"] in ("missing_description", "missing_canonical", "robots_noindex"):
            core_pts -= 4
        elif issue["code"] in ("short_title", "long_title", "short_description", "long_description", "relative_canonical"):
            core_pts -= 2
    core_pts = max(0, core_pts)

    score = max(0, min(100, jld_score + og_pts + tw_pts + core_pts))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"

    actions: list[str] = []
    if extracted["json_ld_errors"]:
        actions.append("Fix malformed JSON-LD <script> syntax errors.")
    if not extracted["json_ld_nodes"]:
        actions.append("Add JSON-LD structured data for a relevant rich-result type.")
    if jld_report["error_count"] > 0:
        actions.append("Populate all missing required Schema.org properties.")
    if social["missing_og"]:
        actions.append(f"Add missing OpenGraph tags: {', '.join(social['missing_og'])}.")
    if social["missing_twitter"]:
        actions.append(f"Add missing Twitter Card tags: {', '.join(social['missing_twitter'])}.")
    if any(i["code"] == "robots_noindex" for i in social["issues"]):
        actions.append("Review 'noindex' meta robots directive if this page should rank.")

    return {
        "score": score,
        "grade": grade,
        "breakdown": {
            "json_ld_pts": jld_score,
            "opengraph_pts": og_pts,
            "twitter_pts": tw_pts,
            "core_meta_pts": core_pts,
        },
        "eligible_rich_results": jld_report["eligible_types"],
        "json_ld_errors": extracted["json_ld_errors"],
        "json_ld_validation": jld_report,
        "social_meta": social,
        "action_items": actions,
    }


def generate_json_ld(schema_type: str, data: dict[str, Any]) -> dict[str, Any]:
    """Generate a validated JSON-LD object and script block for a supported schema type."""
    if not isinstance(data, dict):
        raise ValueError("data must be an object")
    canonical = _TYPE_ALIASES.get(schema_type, schema_type)
    if canonical not in _SCHEMA_RULES:
        supported = ", ".join(sorted(_SCHEMA_RULES))
        raise ValueError(f"Unsupported schema_type '{schema_type}'. Supported: {supported}")

    node: dict[str, Any] = {
        "@context": _SCHEMA_CONTEXT,
        "@type": schema_type,
    }
    for key, value in data.items():
        if key in ("@context", "@type"):
            continue
        node[key] = value

    validation = validate_json_ld(node)
    rendered = json.dumps(node, ensure_ascii=False, indent=2)
    script_tag = f'<script type="application/ld+json">\n{rendered}\n</script>'
    return {
        "schema_type": schema_type,
        "json_ld": node,
        "script_tag": script_tag,
        "validation": validation["nodes"][0],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_structured_data":
            res = extract_structured_data(args["html"])
        elif tool_name == "validate_json_ld":
            res = validate_json_ld(args["items"])
        elif tool_name == "audit_social_meta":
            res = audit_social_meta(args["html"])
        elif tool_name == "audit_html_seo":
            res = audit_html_seo(args["html"])
        elif tool_name == "generate_json_ld":
            res = generate_json_ld(str(args["schema_type"]), args["data"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Schema.org structured data auditor")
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
