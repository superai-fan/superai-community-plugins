"""Pure-stdlib responsive srcset width ladder solver, <picture> compiler, img auditor, and savings modeler."""

from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-responsive-img-set"

_FORMAT_FACTORS = {
    "avif": 0.45,
    "webp": 0.68,
    "jpeg": 1.0,
    "png": 1.15,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_srcset_widths",
        "description": "Compute an optimal responsive image width ladder respecting variant and KB-step budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "min_width": {"type": "integer", "minimum": 100, "default": 320},
                "max_width": {"type": "integer", "minimum": 200, "default": 1600},
                "source_width": {"type": "integer"},
                "max_variants": {"type": "integer", "minimum": 2, "maximum": 12, "default": 6},
                "min_step_kb": {"type": "number", "default": 20.0},
                "source_kb": {"type": "number", "default": 420.0},
            },
        },
    },
    {
        "name": "compile_picture_html",
        "description": "Compile accessible <picture>/srcset HTML with width/height CLS guards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_path": {"type": "string"},
                "alt": {"type": "string"},
                "natural_width": {"type": "integer", "minimum": 1},
                "natural_height": {"type": "integer", "minimum": 1},
                "widths": {"type": "array", "items": {"type": "integer"}},
                "formats": {"type": "array", "items": {"type": "string"}, "default": ["avif", "webp"]},
                "fallback_ext": {"type": "string", "default": "jpg"},
                "sizes": {"type": "string", "default": "100vw"},
                "priority": {"type": "string", "enum": ["hero", "normal", "low"], "default": "normal"},
            },
            "required": ["base_path", "alt", "natural_width", "natural_height"],
        },
    },
    {
        "name": "audit_img_markup",
        "description": "Audit HTML <img> markup for missing alt, CLS dimensions, srcset, and loading hints.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "estimate_payload_savings",
        "description": "Estimate bandwidth savings of responsive srcset + modern formats over a single source image.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_width": {"type": "integer", "minimum": 1},
                "source_kb": {"type": "number", "minimum": 1},
                "widths": {"type": "array", "items": {"type": "integer"}},
                "format": {"type": "string", "enum": ["avif", "webp", "jpeg"], "default": "webp"},
                "viewport_widths": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["source_width", "source_kb", "widths"],
        },
    },
]


def _est_kb(width: int, ref_width: int, ref_kb: float) -> float:
    ratio = (width / max(1, ref_width)) ** 1.75
    return round(max(4.0, ref_kb * ratio), 1)


def compute_srcset_widths(
    min_width: int = 320,
    max_width: int = 1600,
    source_width: int | None = None,
    max_variants: int = 6,
    min_step_kb: float = 20.0,
    source_kb: float = 420.0,
) -> dict[str, Any]:
    """Compute balanced responsive image width ladder avoiding wasteful micro-steps."""
    if min_width < 100 or max_width < min_width:
        raise ValueError("Require 100 <= min_width <= max_width")
    cap_max = min(max_width, int(source_width)) if source_width else max_width
    low = min(min_width, cap_max)
    count = max(2, int(max_variants))
    ref_w = int(source_width) if source_width else cap_max

    if cap_max == low:
        return {"widths": [low], "variant_count": 1, "estimated_sizes_kb": {str(low): _est_kb(low, ref_w, source_kb)}}

    # Geometric progression produces even visual quality steps
    ratio = (cap_max / low) ** (1.0 / (count - 1))
    candidates = [int(round(low * (ratio ** i) / 10.0) * 10) for i in range(count)]
    candidates[0] = low
    candidates[-1] = cap_max

    filtered: list[int] = [candidates[0]]
    for w in candidates[1:-1]:
        prev_kb = _est_kb(filtered[-1], ref_w, source_kb)
        cur_kb = _est_kb(w, ref_w, source_kb)
        if w > filtered[-1] and (cur_kb - prev_kb) >= min_step_kb:
            filtered.append(w)
    if candidates[-1] > filtered[-1]:
        filtered.append(candidates[-1])

    sizes_kb = {str(w): _est_kb(w, ref_w, source_kb) for w in filtered}
    return {
        "min_width": low,
        "max_width": cap_max,
        "variant_count": len(filtered),
        "widths": filtered,
        "estimated_sizes_kb": sizes_kb,
    }


def compile_picture_html(
    base_path: str,
    alt: str,
    natural_width: int,
    natural_height: int,
    widths: list[int] | None = None,
    formats: list[str] | None = None,
    fallback_ext: str = "jpg",
    sizes: str = "100vw",
    priority: str = "normal",
) -> dict[str, Any]:
    """Compile semantic <picture>/srcset HTML with explicit CLS dimension guards."""
    if not isinstance(base_path, str) or not base_path.strip():
        raise ValueError("base_path must be a non-empty string")
    if natural_width <= 0 or natural_height <= 0:
        raise ValueError("natural_width and natural_height must be positive")
    if priority not in {"hero", "normal", "low"}:
        raise ValueError("priority must be 'hero', 'normal', or 'low'")

    base = base_path.strip().rstrip("/")
    chosen_widths = sorted({int(w) for w in (widths or compute_srcset_widths(max_width=natural_width, source_width=natural_width)["widths"]) if int(w) > 0})
    chosen_formats = [f.lower().strip() for f in (formats if formats is not None else ["avif", "webp"])]
    ext = fallback_ext.lstrip(".").lower() or "jpg"
    safe_sizes = html.escape(sizes, quote=True)
    safe_alt = html.escape(alt, quote=True)

    sources: list[str] = []
    for fmt in chosen_formats:
        srcset = ", ".join(f"{html.escape(base, quote=True)}-{w}w.{fmt} {w}w" for w in chosen_widths)
        mime = "image/jpeg" if fmt == "jpg" else f"image/{fmt}"
        sources.append(f'  <source type="{mime}" srcset="{srcset}" sizes="{safe_sizes}">')

    fallback_srcset = ", ".join(f"{html.escape(base, quote=True)}-{w}w.{ext} {w}w" for w in chosen_widths)
    largest_w = chosen_widths[-1]
    fallback_src = f"{html.escape(base, quote=True)}-{largest_w}w.{ext}"

    loading = "eager" if priority == "hero" else "lazy"
    fetchpriority = "high" if priority == "hero" else ("low" if priority == "low" else "auto")
    decoding = "sync" if priority == "hero" else "async"

    img_tag = (
        f'  <img src="{fallback_src}" srcset="{fallback_srcset}" sizes="{safe_sizes}" '
        f'alt="{safe_alt}" width="{natural_width}" height="{natural_height}" '
        f'loading="{loading}" decoding="{decoding}" fetchpriority="{fetchpriority}">'
    )
    picture_html = "\n".join(["<picture>"] + sources + [img_tag, "</picture>"])
    aspect_ratio = round(natural_width / natural_height, 4)

    return {
        "aspect_ratio": aspect_ratio,
        "widths": chosen_widths,
        "formats": chosen_formats,
        "loading": loading,
        "fetchpriority": fetchpriority,
        "html": picture_html,
    }


class _ImgAuditParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.imgs: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "img":
            self.imgs.append({k.lower(): ("" if v is None else v) for k, v in attrs})


def audit_img_markup(markup: str) -> dict[str, Any]:
    """Audit HTML <img> elements for alt, CLS dimensions, srcset, and loading hints."""
    if not isinstance(markup, str) or not markup.strip():
        raise ValueError("html must be a non-empty string")
    parser = _ImgAuditParser()
    parser.feed(markup)
    issues: list[dict[str, str]] = []

    for idx, img in enumerate(parser.imgs):
        target = img.get("src") or f"img[{idx}]"
        if "alt" not in img:
            issues.append({"severity": "error", "rule": "missing-alt", "target": target, "message": "Image tag lacks an alt attribute (use alt=\"\" for decorative images)."})
        if not img.get("width") or not img.get("height"):
            issues.append({"severity": "warning", "rule": "missing-dimensions", "target": target, "message": "Specify explicit width and height attributes to prevent Cumulative Layout Shift (CLS)."})
        if not img.get("srcset"):
            issues.append({"severity": "info", "rule": "missing-srcset", "target": target, "message": "Add srcset/sizes so smaller viewports avoid downloading oversized images."})
        if not img.get("decoding"):
            issues.append({"severity": "info", "rule": "missing-decoding", "target": target, "message": "Add decoding=\"async\" for non-hero images."})
        if img.get("loading") == "lazy" and img.get("fetchpriority") == "high":
            issues.append({"severity": "warning", "rule": "lazy-high-priority-conflict", "target": target, "message": "Do not combine loading=\"lazy\" with fetchpriority=\"high\"."})

    penalty = sum(20 if i["severity"] == "error" else (10 if i["severity"] == "warning" else 3) for i in issues)
    return {
        "image_count": len(parser.imgs),
        "score": max(0, 100 - penalty),
        "passed": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def estimate_payload_savings(
    source_width: int,
    source_kb: float,
    widths: list[int],
    fmt: str = "webp",
    viewport_widths: list[int] | None = None,
) -> dict[str, Any]:
    """Estimate KB and % saved using responsive widths + modern image format."""
    if source_width <= 0 or source_kb <= 0:
        raise ValueError("source_width and source_kb must be positive")
    if not isinstance(widths, list) or not widths:
        raise ValueError("widths must be a non-empty list")
    fmt_key = fmt.lower().strip()
    factor = _FORMAT_FACTORS.get(fmt_key, 1.0)
    sorted_w = sorted({int(w) for w in widths if int(w) > 0})
    vps = viewport_widths if viewport_widths else [360, 390, 768, 1024, 1280, 1440]

    samples: list[dict[str, Any]] = []
    for vp in vps:
        picked = next((w for w in sorted_w if w >= vp), sorted_w[-1])
        served_kb = round(_est_kb(picked, source_width, source_kb) * factor, 1)
        saved_kb = round(source_kb - served_kb, 1)
        samples.append({"viewport_px": vp, "picked_width": picked, "served_kb": served_kb, "saved_kb": saved_kb})

    avg_served = round(sum(s["served_kb"] for s in samples) / len(samples), 1)
    avg_saved = round(source_kb - avg_served, 1)
    savings_pct = round((avg_saved / source_kb) * 100.0, 1)
    return {
        "source_kb": source_kb,
        "format": fmt_key,
        "avg_served_kb": avg_served,
        "avg_saved_kb": avg_saved,
        "savings_pct": savings_pct,
        "by_viewport": samples,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-responsive-img-set."""
    args = arguments or {}
    if name == "compute_srcset_widths":
        return compute_srcset_widths(
            min_width=int(args.get("min_width", 320)),
            max_width=int(args.get("max_width", 1600)),
            source_width=int(args["source_width"]) if args.get("source_width") is not None else None,
            max_variants=int(args.get("max_variants", 6)),
            min_step_kb=float(args.get("min_step_kb", 20.0)),
            source_kb=float(args.get("source_kb", 420.0)),
        )
    if name == "compile_picture_html":
        for req in ("base_path", "alt", "natural_width", "natural_height"):
            if req not in args:
                raise ValueError(f"Missing required argument: {req}")
        return compile_picture_html(
            str(args["base_path"]),
            str(args["alt"]),
            int(args["natural_width"]),
            int(args["natural_height"]),
            widths=args.get("widths"),
            formats=args.get("formats"),
            fallback_ext=str(args.get("fallback_ext", "jpg")),
            sizes=str(args.get("sizes", "100vw")),
            priority=str(args.get("priority", "normal")),
        )
    if name == "audit_img_markup":
        if "html" not in args:
            raise ValueError("Missing required argument: html")
        return audit_img_markup(str(args["html"]))
    if name == "estimate_payload_savings":
        for req in ("source_width", "source_kb", "widths"):
            if req not in args:
                raise ValueError(f"Missing required argument: {req}")
        return estimate_payload_savings(
            int(args["source_width"]),
            float(args["source_kb"]),
            args["widths"],
            fmt=str(args.get("format", "webp")),
            viewport_widths=args.get("viewport_widths"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Responsive srcset & Picture Tag Compiler")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
