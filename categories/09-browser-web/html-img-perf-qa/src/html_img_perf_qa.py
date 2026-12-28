"""Pure-stdlib HTML img/picture/source performance and CLS auditor."""

from __future__ import annotations

import argparse
from collections import Counter
from html import escape as html_escape
from html.parser import HTMLParser
import json
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-html-img-perf-qa"

_MODERN_EXTS: frozenset[str] = frozenset({".avif", ".webp", ".svg"})
_LEGACY_EXTS: frozenset[str] = frozenset({".jpg", ".jpeg", ".png", ".gif", ".bmp"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_image_elements",
        "description": "Extract <img>, <picture>, and <source> image metadata from raw HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_image_perf",
        "description": "Audit HTML images for CLS dimensions, hero lazy-loading anti-patterns, srcset/sizes, decoding, and alt coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "hero_count": {"type": "integer"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "check_modern_formats",
        "description": "Calculate modern format (AVIF/WebP/SVG) vs legacy format share across HTML images and picture sources.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "generate_optimized_img",
        "description": "Generate a CLS-safe, performance-tuned HTML <img> tag for hero or below-the-fold placement.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "src": {"type": "string"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "alt": {"type": "string"},
                "is_hero": {"type": "boolean"},
                "srcset": {"type": "string"},
                "sizes": {"type": "string"},
            },
            "required": ["src", "width", "height", "alt"],
        },
    },
    {
        "name": "summarize_image_metrics",
        "description": "Return compact coverage metrics for dimensions, alt, srcset, lazy-loading, and decoding hints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
]


class _ImageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.images: list[dict[str, Any]] = []
        self.picture_count = 0
        self._in_picture = False
        self._pic_sources: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lt = tag.lower()
        amap = {k.lower(): (v if v is not None else "").strip() for k, v in attrs if k}
        if lt == "picture":
            self.picture_count += 1
            self._in_picture = True
            self._pic_sources = []
        elif lt == "source" and self._in_picture:
            self._pic_sources.append({
                "srcset": amap.get("srcset", ""),
                "type": amap.get("type", "").lower(),
                "sizes": amap.get("sizes", ""),
            })
        elif lt == "img":
            self.images.append({
                "index": len(self.images),
                "src": amap.get("src", ""),
                "width": amap.get("width", ""),
                "height": amap.get("height", ""),
                "has_alt": "alt" in amap,
                "alt": amap.get("alt", ""),
                "loading": amap.get("loading", "").lower(),
                "decoding": amap.get("decoding", "").lower(),
                "fetchpriority": amap.get("fetchpriority", "").lower(),
                "srcset": amap.get("srcset", ""),
                "sizes": amap.get("sizes", ""),
                "in_picture": self._in_picture,
                "picture_sources": list(self._pic_sources) if self._in_picture else [],
            })

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "picture":
            self._in_picture = False
            self._pic_sources = []


def _parse_images(html: str) -> tuple[list[dict[str, Any]], int]:
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _ImageParser()
    parser.feed(html)
    parser.close()
    return parser.images, parser.picture_count


def _url_ext(url: str) -> str:
    path = urlsplit(url.strip()).path.lower()
    dot = path.rfind(".")
    return path[dot:] if dot != -1 else ""


def extract_image_elements(html: str) -> dict[str, Any]:
    """Extract all <img> elements and enclosing <picture>/<source> tags."""
    images, pic_count = _parse_images(html)
    return {
        "image_count": len(images),
        "picture_count": pic_count,
        "images": images,
    }


def check_modern_formats(html: str) -> dict[str, Any]:
    """Measure modern format (AVIF/WebP/SVG) vs legacy format share."""
    images, _ = _parse_images(html)
    ext_counts: Counter[str] = Counter()
    modern = 0
    legacy = 0

    for img in images:
        pic_types = [s["type"] for s in img["picture_sources"] if s["type"]]
        if any(t in ("image/avif", "image/webp", "image/svg+xml") for t in pic_types):
            modern += 1
            ext_counts["picture_modern"] += 1
            continue
        ext = _url_ext(img["src"])
        if ext:
            ext_counts[ext] += 1
        if ext in _MODERN_EXTS:
            modern += 1
        elif ext in _LEGACY_EXTS:
            legacy += 1

    total = len(images)
    pct = round((modern / total) * 100.0, 2) if total else 100.0
    return {
        "image_count": total,
        "modern_count": modern,
        "legacy_count": legacy,
        "modern_share_pct": pct,
        "format_counts": dict(sorted(ext_counts.items())),
    }


def audit_image_perf(html: str, hero_count: int = 1) -> dict[str, Any]:
    """Audit HTML images for CLS, LCP lazy-loading, srcset, decoding, and alt."""
    images, _ = _parse_images(html)
    findings: list[dict[str, Any]] = []

    for img in images:
        idx = img["index"]
        target = img["src"] or f"img[{idx}]"
        is_hero = idx < hero_count or img["fetchpriority"] == "high"
        has_dims = bool(img["width"]) and bool(img["height"])

        if not has_dims:
            findings.append({"severity": "high", "code": "missing_dimensions", "target": target, "message": "Missing explicit width/height attributes; risk of Cumulative Layout Shift (CLS)"})
        if is_hero and img["loading"] == "lazy":
            findings.append({"severity": "error", "code": "hero_lazy_loaded", "target": target, "message": "Above-the-fold/hero image must not use loading='lazy'; hurts LCP"})
        if not is_hero and not img["loading"]:
            findings.append({"severity": "info", "code": "consider_lazy_loading", "target": target, "message": "Consider loading='lazy' for below-the-fold images"})
        if is_hero and img["fetchpriority"] != "high":
            findings.append({"severity": "info", "code": "hero_missing_fetchpriority", "target": target, "message": "Add fetchpriority='high' on the primary hero/LCP image"})
        if img["srcset"] and not img["sizes"] and "w" in img["srcset"]:
            findings.append({"severity": "warning", "code": "srcset_missing_sizes", "target": target, "message": "Width-descriptor srcset should specify a matching sizes attribute"})
        if not img["has_alt"]:
            findings.append({"severity": "high", "code": "missing_alt", "target": target, "message": "Image is missing an alt attribute"})
        if not is_hero and not img["decoding"]:
            findings.append({"severity": "info", "code": "missing_decoding_async", "target": target, "message": "Consider decoding='async' for non-critical images"})

        if not img["in_picture"] and _url_ext(img["src"]) in (".jpg", ".jpeg", ".png"):
            findings.append({"severity": "info", "code": "legacy_image_format", "target": target, "message": "Consider serving AVIF or WebP via <picture> or content negotiation"})

    weights = {"error": 20, "high": 14, "warning": 8, "info": 2}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "image_count": len(images),
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
        "formats": check_modern_formats(html),
    }


def generate_optimized_img(
    src: str,
    width: int,
    height: int,
    alt: str,
    is_hero: bool = False,
    srcset: str | None = None,
    sizes: str | None = None,
) -> dict[str, Any]:
    """Generate a CLS-safe, LCP-friendly HTML <img> element."""
    if not src.strip() or width <= 0 or height <= 0:
        raise ValueError("src must be non-empty and width/height must be positive")
    attrs = [
        f'src="{html_escape(src.strip(), quote=True)}"',
        f'width="{int(width)}"',
        f'height="{int(height)}"',
        f'alt="{html_escape(alt, quote=True)}"',
    ]
    if srcset:
        attrs.append(f'srcset="{html_escape(srcset.strip(), quote=True)}"')
        if sizes:
            attrs.append(f'sizes="{html_escape(sizes.strip(), quote=True)}"')
    if is_hero:
        attrs.append('fetchpriority="high"')
        attrs.append('decoding="sync"')
    else:
        attrs.append('loading="lazy"')
        attrs.append('decoding="async"')
    tag = f'<img {" ".join(attrs)} />'
    return {"html": tag, "is_hero": is_hero, "audit": audit_image_perf(tag, hero_count=1 if is_hero else 0)}


def summarize_image_metrics(html: str) -> dict[str, Any]:
    """Return compact coverage percentages for HTML image best practices."""
    images, pic_count = _parse_images(html)
    n = len(images)
    if n == 0:
        return {
            "image_count": 0,
            "picture_count": pic_count,
            "dimensions_pct": 100.0,
            "alt_pct": 100.0,
            "srcset_pct": 100.0,
            "lazy_pct": 100.0,
            "decoding_pct": 100.0,
        }
    return {
        "image_count": n,
        "picture_count": pic_count,
        "dimensions_pct": round(sum(1 for i in images if i["width"] and i["height"]) / n * 100.0, 2),
        "alt_pct": round(sum(1 for i in images if i["has_alt"]) / n * 100.0, 2),
        "srcset_pct": round(sum(1 for i in images if i["srcset"] or i["in_picture"]) / n * 100.0, 2),
        "lazy_pct": round(sum(1 for i in images if i["loading"] == "lazy") / n * 100.0, 2),
        "decoding_pct": round(sum(1 for i in images if i["decoding"]) / n * 100.0, 2),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_image_elements":
            res = extract_image_elements(args["html"])
        elif tool_name == "audit_image_perf":
            res = audit_image_perf(args["html"], hero_count=int(args.get("hero_count", 1)))
        elif tool_name == "check_modern_formats":
            res = check_modern_formats(args["html"])
        elif tool_name == "generate_optimized_img":
            res = generate_optimized_img(
                src=args["src"],
                width=int(args["width"]),
                height=int(args["height"]),
                alt=str(args["alt"]),
                is_hero=bool(args.get("is_hero", False)),
                srcset=args.get("srcset"),
                sizes=args.get("sizes"),
            )
        elif tool_name == "summarize_image_metrics":
            res = summarize_image_metrics(args["html"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTML image performance auditor")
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
