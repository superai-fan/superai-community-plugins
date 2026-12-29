"""Pure-stdlib social link-preview card simulator for OpenGraph and Twitter/X meta tags."""

from __future__ import annotations

import argparse
from html import escape as html_escape
from html.parser import HTMLParser
import json
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-opengraph-card-sim"

_PLATFORM_LIMITS: dict[str, dict[str, Any]] = {
    "x_twitter": {
        "title_max": 70,
        "desc_max": 200,
        "ideal_ratio": 1.91,
        "min_width": 300,
        "requires_twitter_card": True,
    },
    "slack": {
        "title_max": 80,
        "desc_max": 180,
        "ideal_ratio": 1.91,
        "min_width": 400,
        "requires_twitter_card": False,
    },
    "discord": {
        "title_max": 90,
        "desc_max": 220,
        "ideal_ratio": 1.91,
        "min_width": 300,
        "requires_twitter_card": False,
    },
    "linkedin": {
        "title_max": 110,
        "desc_max": 160,
        "ideal_ratio": 1.91,
        "min_width": 600,
        "requires_twitter_card": False,
    },
    "generic_og": {
        "title_max": 60,
        "desc_max": 155,
        "ideal_ratio": 1.91,
        "min_width": 600,
        "requires_twitter_card": False,
    },
}
_VALID_CARDS: frozenset[str] = frozenset({"summary", "summary_large_image", "app", "player"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_card_meta",
        "description": "Extract OpenGraph, Twitter/X, title, description, theme-color, and icon metadata from raw HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "simulate_platform_previews",
        "description": "Simulate resolved link-preview cards, truncation, and aspect ratios across X/Twitter, Slack, Discord, LinkedIn, and generic OpenGraph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "meta": {"type": "object"},
                "platforms": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "audit_card_readiness",
        "description": "Audit social card completeness, HTTPS image URLs, alt text, card type, and image aspect ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "meta": {"type": "object"},
            },
        },
    },
    {
        "name": "generate_social_meta_tags",
        "description": "Generate clean, escaped OpenGraph and Twitter/X HTML meta tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "description": {"type": "string"},
                "url": {"type": "string"},
                "image": {"type": "string"},
                "image_alt": {"type": "string"},
                "image_width": {"type": "integer"},
                "image_height": {"type": "integer"},
                "site_name": {"type": "string"},
                "og_type": {"type": "string"},
                "twitter_card": {"type": "string"},
                "theme_color": {"type": "string"},
            },
            "required": ["title", "description", "url"],
        },
    },
    {
        "name": "compare_card_variants",
        "description": "A/B compare two social preview card HTML documents or metadata objects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "variant_a": {"description": "HTML string or meta dict for variant A."},
                "variant_b": {"description": "HTML string or meta dict for variant B."},
            },
            "required": ["variant_a", "variant_b"],
        },
    },
]


class _CardMetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.og: dict[str, str] = {}
        self.twitter: dict[str, str] = {}
        self.standard: dict[str, str] = {}
        self.icons: list[str] = []
        self._in_title = False
        self._title_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lt = tag.lower()
        amap = {k.lower(): (v or "").strip() for k, v in attrs if k}
        if lt == "title":
            self._in_title = True
        elif lt == "meta":
            content = amap.get("content", "")
            prop = amap.get("property", "").lower()
            name = amap.get("name", "").lower()
            if prop.startswith("og:"):
                self.og[prop] = content
            elif name.startswith("twitter:") or prop.startswith("twitter:"):
                key = name if name.startswith("twitter:") else prop
                self.twitter[key] = content
            elif name:
                self.standard[name] = content
        elif lt == "link":
            rels = amap.get("rel", "").lower().split()
            if ("icon" in rels or "shortcut" in rels) and amap.get("href"):
                self.icons.append(amap["href"])

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)

    def title(self) -> str:
        return " ".join("".join(self._title_parts).split())


def _safe_int(val: Any) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        n = int(str(val).strip())
        return n if n > 0 else None
    except ValueError:
        return None


def extract_card_meta(html: str) -> dict[str, Any]:
    """Extract social card metadata from raw HTML."""
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _CardMetaParser()
    parser.feed(html)
    parser.close()
    return {
        "title": parser.title(),
        "description": parser.standard.get("description", ""),
        "theme_color": parser.standard.get("theme-color"),
        "icons": parser.icons,
        "opengraph": parser.og,
        "twitter": parser.twitter,
    }


def _coerce_meta(html: str | None = None, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    if html is not None:
        return extract_card_meta(html)
    if isinstance(meta, dict):
        return {
            "title": str(meta.get("title") or ""),
            "description": str(meta.get("description") or ""),
            "theme_color": meta.get("theme_color"),
            "icons": list(meta.get("icons") or []),
            "opengraph": {str(k).lower(): str(v) for k, v in (meta.get("opengraph") or {}).items()},
            "twitter": {str(k).lower(): str(v) for k, v in (meta.get("twitter") or {}).items()},
        }
    raise ValueError("Provide either 'html' or 'meta'")


def _truncate(text: str, limit: int) -> tuple[str, bool]:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean, False
    return clean[: max(0, limit - 1)].rstrip() + "…", True


def _aspect_info(og: dict[str, str]) -> dict[str, Any]:
    w = _safe_int(og.get("og:image:width"))
    h = _safe_int(og.get("og:image:height"))
    if not w or not h:
        return {"width": w, "height": h, "ratio": None, "ratio_status": "unknown"}
    ratio = round(w / h, 2)
    if 1.6 <= ratio <= 2.2:
        status = "optimal_landscape"
    elif 0.9 <= ratio <= 1.2:
        status = "square_ok"
    elif ratio > 2.2:
        status = "too_wide_crop_risk"
    else:
        status = "tall_crop_risk"
    return {"width": w, "height": h, "ratio": ratio, "ratio_status": status}


def _resolve_fields(data: dict[str, Any]) -> dict[str, Any]:
    og = data["opengraph"]
    tw = data["twitter"]
    title = og.get("og:title") or tw.get("twitter:title") or data["title"]
    desc = og.get("og:description") or tw.get("twitter:description") or data["description"]
    image = og.get("og:image") or tw.get("twitter:image") or ""
    image_alt = og.get("og:image:alt") or tw.get("twitter:image:alt") or ""
    url = og.get("og:url") or ""
    card = (tw.get("twitter:card") or ("summary_large_image" if image else "summary")).lower()
    host = urlsplit(url).netloc.lower() if url else ""
    return {
        "title": title,
        "title_source": "og:title" if og.get("og:title") else "twitter:title" if tw.get("twitter:title") else "title_tag" if data["title"] else "missing",
        "description": desc,
        "description_source": "og:description" if og.get("og:description") else "twitter:description" if tw.get("twitter:description") else "meta_description" if data["description"] else "missing",
        "image": image,
        "image_alt": image_alt,
        "url": url,
        "domain": host,
        "site_name": og.get("og:site_name") or host,
        "og_type": og.get("og:type") or "website",
        "twitter_card": card,
        "twitter_card_explicit": "twitter:card" in tw,
        "image_dims": _aspect_info(og),
        "theme_color": data.get("theme_color"),
    }


def simulate_platform_previews(
    html: str | None = None,
    meta: dict[str, Any] | None = None,
    platforms: list[str] | None = None,
) -> dict[str, Any]:
    """Simulate link-preview cards across multiple chat and social platforms."""
    data = _coerce_meta(html=html, meta=meta)
    resolved = _resolve_fields(data)
    selected = platforms if platforms else list(_PLATFORM_LIMITS.keys())
    out: dict[str, Any] = {}
    for pname in selected:
        key = str(pname).lower()
        if key not in _PLATFORM_LIMITS:
            raise ValueError(f"Unsupported platform '{pname}'. Supported: {sorted(_PLATFORM_LIMITS)}")
        spec = _PLATFORM_LIMITS[key]
        t_text, t_trunc = _truncate(resolved["title"], spec["title_max"])
        d_text, d_trunc = _truncate(resolved["description"], spec["desc_max"])
        warnings: list[str] = []
        if not resolved["title"]:
            warnings.append("missing_title")
        if t_trunc:
            warnings.append("title_truncated")
        if d_trunc:
            warnings.append("description_truncated")
        if not resolved["image"]:
            warnings.append("missing_image")
        elif resolved["image_dims"]["width"] and resolved["image_dims"]["width"] < spec["min_width"]:
            warnings.append("image_below_min_width")
        if resolved["image_dims"]["ratio_status"] in ("too_wide_crop_risk", "tall_crop_risk"):
            warnings.append(resolved["image_dims"]["ratio_status"])
        if spec["requires_twitter_card"] and not resolved["twitter_card_explicit"]:
            warnings.append("implicit_twitter_card")
        out[key] = {
            "rendered_title": t_text,
            "title_truncated": t_trunc,
            "rendered_description": d_text,
            "description_truncated": d_trunc,
            "image": resolved["image"] or None,
            "image_alt": resolved["image_alt"] or None,
            "domain": resolved["domain"] or None,
            "card_type": resolved["twitter_card"],
            "warnings": warnings,
        }
    return {"resolved": resolved, "platforms": out}


def audit_card_readiness(html: str | None = None, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    """Audit social card readiness and compute a 0-100 score."""
    data = _coerce_meta(html=html, meta=meta)
    resolved = _resolve_fields(data)
    og = data["opengraph"]
    tw = data["twitter"]
    findings: list[dict[str, str]] = []

    if not resolved["title"]:
        findings.append({"severity": "critical", "code": "missing_title", "message": "No og:title, twitter:title, or <title> found"})
    elif len(resolved["title"]) > 70:
        findings.append({"severity": "warning", "code": "long_title", "message": f"Title ({len(resolved['title'])} chars) may truncate on social cards"})

    if not resolved["description"]:
        findings.append({"severity": "high", "code": "missing_description", "message": "No og:description, twitter:description, or meta description found"})
    elif len(resolved["description"]) > 160:
        findings.append({"severity": "info", "code": "long_description", "message": f"Description ({len(resolved['description'])} chars) may truncate on LinkedIn/OG"})

    img = resolved["image"]
    if not img:
        findings.append({"severity": "high", "code": "missing_image", "message": "Missing og:image / twitter:image for visual preview card"})
    else:
        split = urlsplit(img)
        if split.scheme not in ("http", "https") or not split.netloc:
            findings.append({"severity": "critical", "code": "relative_image_url", "message": "Card image URL must be an absolute HTTPS URL"})
        elif split.scheme == "http":
            findings.append({"severity": "warning", "code": "insecure_image_url", "message": "Use HTTPS for card images to prevent mixed-content blocks"})
        if not resolved["image_alt"]:
            findings.append({"severity": "info", "code": "missing_image_alt", "message": "Add og:image:alt / twitter:image:alt for accessibility"})

    dims = resolved["image_dims"]
    if img and dims["ratio"] is None:
        findings.append({"severity": "info", "code": "missing_image_dims", "message": "Declare og:image:width and og:image:height for instant crawler layout"})
    elif dims["ratio_status"] in ("too_wide_crop_risk", "tall_crop_risk"):
        findings.append({"severity": "warning", "code": "suboptimal_aspect_ratio", "message": f"Image aspect ratio {dims['ratio']} deviates from recommended 1.91:1"})

    if not og.get("og:url"):
        findings.append({"severity": "warning", "code": "missing_og_url", "message": "Missing canonical og:url"})
    if "twitter:card" not in tw:
        findings.append({"severity": "warning", "code": "missing_twitter_card", "message": "Explicitly declare twitter:card (e.g. summary_large_image)"})
    elif tw["twitter:card"].lower() not in _VALID_CARDS:
        findings.append({"severity": "error", "code": "invalid_twitter_card", "message": f"Invalid twitter:card '{tw['twitter:card']}'"})

    weights = {"critical": 25, "error": 20, "high": 15, "warning": 8, "info": 3}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
        "resolved": resolved,
    }


def generate_social_meta_tags(
    title: str,
    description: str,
    url: str,
    image: str | None = None,
    image_alt: str | None = None,
    image_width: int | None = None,
    image_height: int | None = None,
    site_name: str | None = None,
    og_type: str = "website",
    twitter_card: str = "summary_large_image",
    theme_color: str | None = None,
) -> dict[str, Any]:
    """Generate clean, escaped OpenGraph and Twitter/X HTML meta tags."""
    if not title.strip() or not description.strip() or not url.strip():
        raise ValueError("title, description, and url must be non-empty strings")
    if twitter_card.lower() not in _VALID_CARDS:
        raise ValueError(f"twitter_card must be one of: {sorted(_VALID_CARDS)}")

    tags = [
        f'<meta name="description" content="{html_escape(description.strip(), quote=True)}" />',
        f'<meta property="og:type" content="{html_escape(og_type.strip(), quote=True)}" />',
        f'<meta property="og:title" content="{html_escape(title.strip(), quote=True)}" />',
        f'<meta property="og:description" content="{html_escape(description.strip(), quote=True)}" />',
        f'<meta property="og:url" content="{html_escape(url.strip(), quote=True)}" />',
    ]
    if site_name:
        tags.append(f'<meta property="og:site_name" content="{html_escape(site_name.strip(), quote=True)}" />')
    if image:
        tags.append(f'<meta property="og:image" content="{html_escape(image.strip(), quote=True)}" />')
        if image_alt:
            tags.append(f'<meta property="og:image:alt" content="{html_escape(image_alt.strip(), quote=True)}" />')
        if image_width:
            tags.append(f'<meta property="og:image:width" content="{int(image_width)}" />')
        if image_height:
            tags.append(f'<meta property="og:image:height" content="{int(image_height)}" />')
    tags.extend([
        f'<meta name="twitter:card" content="{html_escape(twitter_card.strip(), quote=True)}" />',
        f'<meta name="twitter:title" content="{html_escape(title.strip(), quote=True)}" />',
        f'<meta name="twitter:description" content="{html_escape(description.strip(), quote=True)}" />',
    ])
    if image:
        tags.append(f'<meta name="twitter:image" content="{html_escape(image.strip(), quote=True)}" />')
        if image_alt:
            tags.append(f'<meta name="twitter:image:alt" content="{html_escape(image_alt.strip(), quote=True)}" />')
    if theme_color:
        tags.append(f'<meta name="theme-color" content="{html_escape(theme_color.strip(), quote=True)}" />')

    snippet = "\n".join(tags)
    audit = audit_card_readiness(html=f"<html><head><title>{html_escape(title)}</title>\n{snippet}\n</head></html>")
    return {
        "tag_count": len(tags),
        "html_snippet": snippet,
        "audit_score": audit["score"],
        "audit_grade": audit["grade"],
    }


def compare_card_variants(variant_a: Any, variant_b: Any) -> dict[str, Any]:
    """Compare two HTML strings or meta dicts across platforms and readiness score."""
    audit_a = audit_card_readiness(html=variant_a) if isinstance(variant_a, str) else audit_card_readiness(meta=variant_a)
    audit_b = audit_card_readiness(html=variant_b) if isinstance(variant_b, str) else audit_card_readiness(meta=variant_b)
    prev_a = simulate_platform_previews(meta=None, html=variant_a) if isinstance(variant_a, str) else simulate_platform_previews(meta=variant_a)
    prev_b = simulate_platform_previews(meta=None, html=variant_b) if isinstance(variant_b, str) else simulate_platform_previews(meta=variant_b)

    delta = audit_b["score"] - audit_a["score"]
    winner = "variant_b" if delta > 0 else "variant_a" if delta < 0 else "tie"
    platform_diffs: dict[str, dict[str, Any]] = {}
    for pname in _PLATFORM_LIMITS:
        wa = prev_a["platforms"][pname]["warnings"]
        wb = prev_b["platforms"][pname]["warnings"]
        platform_diffs[pname] = {"variant_a_warnings": wa, "variant_b_warnings": wb}
    return {
        "winner": winner,
        "score_a": audit_a["score"],
        "score_b": audit_b["score"],
        "score_delta": delta,
        "platform_diffs": platform_diffs,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_card_meta":
            res = extract_card_meta(args["html"])
        elif tool_name == "simulate_platform_previews":
            res = simulate_platform_previews(html=args.get("html"), meta=args.get("meta"), platforms=args.get("platforms"))
        elif tool_name == "audit_card_readiness":
            res = audit_card_readiness(html=args.get("html"), meta=args.get("meta"))
        elif tool_name == "generate_social_meta_tags":
            res = generate_social_meta_tags(
                title=str(args["title"]),
                description=str(args["description"]),
                url=str(args["url"]),
                image=args.get("image"),
                image_alt=args.get("image_alt"),
                image_width=int(args["image_width"]) if args.get("image_width") is not None else None,
                image_height=int(args["image_height"]) if args.get("image_height") is not None else None,
                site_name=args.get("site_name"),
                og_type=str(args.get("og_type", "website")),
                twitter_card=str(args.get("twitter_card", "summary_large_image")),
                theme_color=args.get("theme_color"),
            )
        elif tool_name == "compare_card_variants":
            res = compare_card_variants(args["variant_a"], args["variant_b"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline OpenGraph card simulator")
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
