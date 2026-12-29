"""Mobile Device Viewport & Safe-Area Catalog - stdlib only.

Catalogs representative phone, tablet, and foldable viewports with safe-area
insets, classifies responsive breakpoints, calculates @1x/@2x/@3x/@4x DPR asset
matrices, and generates copy-ready CSS media-query snippets.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-screen-breakpoint"

DEVICE_CATALOG: list[dict[str, Any]] = [
    {
        "id": "compact-phone",
        "name": "Compact Phone (360)",
        "category": "phone",
        "width": 360,
        "height": 740,
        "dpr": 3.0,
        "insets": {"top": 24, "right": 0, "bottom": 16, "left": 0},
    },
    {
        "id": "modern-phone-std",
        "name": "Standard Notch Phone (390)",
        "category": "phone",
        "width": 390,
        "height": 844,
        "dpr": 3.0,
        "insets": {"top": 47, "right": 0, "bottom": 34, "left": 0},
    },
    {
        "id": "island-phone",
        "name": "Dynamic Island Phone (393)",
        "category": "phone",
        "width": 393,
        "height": 852,
        "dpr": 3.0,
        "insets": {"top": 59, "right": 0, "bottom": 34, "left": 0},
    },
    {
        "id": "large-phone",
        "name": "Large Pro Phone (430)",
        "category": "phone",
        "width": 430,
        "height": 932,
        "dpr": 3.0,
        "insets": {"top": 59, "right": 0, "bottom": 34, "left": 0},
    },
    {
        "id": "foldable-cover",
        "name": "Foldable Cover Screen (344)",
        "category": "foldable",
        "width": 344,
        "height": 882,
        "dpr": 2.625,
        "insets": {"top": 32, "right": 0, "bottom": 24, "left": 0},
    },
    {
        "id": "foldable-inner",
        "name": "Foldable Unfolded Inner (717)",
        "category": "foldable",
        "width": 717,
        "height": 808,
        "dpr": 2.625,
        "insets": {"top": 24, "right": 0, "bottom": 20, "left": 0},
    },
    {
        "id": "tablet-mini",
        "name": "Mini Tablet Portrait (744)",
        "category": "tablet",
        "width": 744,
        "height": 1133,
        "dpr": 2.0,
        "insets": {"top": 24, "right": 0, "bottom": 20, "left": 0},
    },
    {
        "id": "tablet-std",
        "name": "Standard Tablet Portrait (820)",
        "category": "tablet",
        "width": 820,
        "height": 1180,
        "dpr": 2.0,
        "insets": {"top": 24, "right": 0, "bottom": 20, "left": 0},
    },
    {
        "id": "tablet-pro-wide",
        "name": "Pro Tablet Landscape (1366)",
        "category": "tablet",
        "width": 1366,
        "height": 1024,
        "dpr": 2.0,
        "insets": {"top": 24, "right": 0, "bottom": 20, "left": 0},
    },
]

DEFAULT_BREAKPOINTS: list[dict[str, Any]] = [
    {"name": "xs", "min_width": 0, "columns": 4, "gutter_px": 12},
    {"name": "sm", "min_width": 480, "columns": 6, "gutter_px": 16},
    {"name": "md", "min_width": 768, "columns": 8, "gutter_px": 20},
    {"name": "lg", "min_width": 1024, "columns": 12, "gutter_px": 24},
    {"name": "xl", "min_width": 1280, "columns": 12, "gutter_px": 28},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_device_viewports",
        "description": "List representative mobile, foldable, and tablet viewport presets with safe-area insets and DPR values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "enum": ["phone", "foldable", "tablet"], "description": "Optional device category filter."},
                "min_width": {"type": "integer", "description": "Optional minimum logical width filter."},
                "max_width": {"type": "integer", "description": "Optional maximum logical width filter."},
            },
        },
    },
    {
        "name": "classify_viewport_breakpoint",
        "description": "Classify a logical viewport width/height into responsive breakpoint tier, orientation, and safe usable area.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "description": "Logical viewport width in CSS px."},
                "height": {"type": "integer", "description": "Logical viewport height in CSS px."},
                "dpr": {"type": "number", "description": "Device pixel ratio (default 2.0)."},
                "insets": {"type": "object", "description": "Optional {top, right, bottom, left} safe-area inset px."},
            },
            "required": ["width", "height"],
        },
    },
    {
        "name": "compute_dpr_asset_matrix",
        "description": "Calculate physical pixel dimensions and decoded RGBA bitmap memory across @1x, @2x, @3x, and @4x asset scales.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "logical_width": {"type": "integer", "description": "Logical width in CSS px."},
                "logical_height": {"type": "integer", "description": "Logical height in CSS px."},
                "scales": {"type": "array", "items": {"type": "number"}, "description": "Scale multipliers (default [1, 2, 3])."},
            },
            "required": ["logical_width", "logical_height"],
        },
    },
    {
        "name": "generate_css_media_queries",
        "description": "Generate copy-ready mobile-first CSS @media breakpoints and safe-area env() padding rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_safe_area": {"type": "boolean", "description": "Include env(safe-area-inset-*) utility class (default true)."},
                "include_dpr_rules": {"type": "boolean", "description": "Include high-DPI min-resolution media rules (default true)."},
                "breakpoints": {"type": "array", "description": "Optional custom list of {name, min_width, columns, gutter_px}."},
            },
        },
    },
]


def list_device_viewports(
    category: str | None = None,
    min_width: int | None = None,
    max_width: int | None = None,
) -> dict[str, Any]:
    """Filter built-in device viewport presets."""
    cat = str(category).strip().lower() if category else None
    if cat and cat not in ("phone", "foldable", "tablet"):
        raise ValueError(f"Unsupported category '{cat}'")

    results: list[dict[str, Any]] = []
    for dev in DEVICE_CATALOG:
        if cat and dev["category"] != cat:
            continue
        if min_width is not None and dev["width"] < int(min_width):
            continue
        if max_width is not None and dev["width"] > int(max_width):
            continue
        insets = dev["insets"]
        usable_h = dev["height"] - insets["top"] - insets["bottom"]
        usable_w = dev["width"] - insets["left"] - insets["right"]
        results.append(
            {
                **dev,
                "usable_width": usable_w,
                "usable_height": usable_h,
                "physical_width": int(round(dev["width"] * dev["dpr"])),
                "physical_height": int(round(dev["height"] * dev["dpr"])),
            }
        )

    return {
        "count": len(results),
        "devices": results,
    }


def classify_viewport_breakpoint(
    width: int,
    height: int,
    dpr: float = 2.0,
    insets: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Classify viewport dimensions into breakpoint tier, orientation, and safe area."""
    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise ValueError("width must be a positive integer")
    if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValueError("height must be a positive integer")
    ratio = float(dpr)
    if ratio <= 0 or ratio > 6:
        raise ValueError("dpr must be in (0, 6]")

    ins = insets if isinstance(insets, dict) else {}
    top = max(0, int(ins.get("top", 0)))
    right = max(0, int(ins.get("right", 0)))
    bottom = max(0, int(ins.get("bottom", 0)))
    left = max(0, int(ins.get("left", 0)))

    tier = DEFAULT_BREAKPOINTS[0]
    for bp in DEFAULT_BREAKPOINTS:
        if width >= bp["min_width"]:
            tier = bp

    orientation = "landscape" if width > height else ("square" if width == height else "portrait")
    usable_w = max(0, width - left - right)
    usable_h = max(0, height - top - bottom)
    aspect = round(width / height, 3)

    return {
        "width": width,
        "height": height,
        "dpr": ratio,
        "orientation": orientation,
        "aspect_ratio": aspect,
        "breakpoint": tier["name"],
        "recommended_columns": tier["columns"],
        "recommended_gutter_px": tier["gutter_px"],
        "usable_width": usable_w,
        "usable_height": usable_h,
        "safe_area_loss_pct": round((1.0 - (usable_w * usable_h) / (width * height)) * 100.0, 2),
        "physical_resolution": f"{int(round(width * ratio))}x{int(round(height * ratio))}",
        "recommended_touch_target_px": 44 if width < 768 else 38,
    }


def compute_dpr_asset_matrix(
    logical_width: int,
    logical_height: int,
    scales: list[float] | None = None,
) -> dict[str, Any]:
    """Compute @1x/@2x/@3x/@4x physical asset sizes and RGBA bitmap memory."""
    if isinstance(logical_width, bool) or not isinstance(logical_width, int) or logical_width <= 0:
        raise ValueError("logical_width must be a positive integer")
    if isinstance(logical_height, bool) or not isinstance(logical_height, int) or logical_height <= 0:
        raise ValueError("logical_height must be a positive integer")

    scale_list = scales if isinstance(scales, list) and scales else [1.0, 2.0, 3.0]
    variants: list[dict[str, Any]] = []
    for raw_s in scale_list:
        s = float(raw_s)
        if s <= 0 or s > 5:
            raise ValueError(f"Invalid DPR scale {s}")
        pw = int(round(logical_width * s))
        ph = int(round(logical_height * s))
        rgba_bytes = pw * ph * 4
        tag = f"@{int(s)}x" if s.is_integer() else f"@{s}x"
        variants.append(
            {
                "scale": s,
                "suffix": tag,
                "pixel_width": pw,
                "pixel_height": ph,
                "dimensions": f"{pw}x{ph}",
                "decoded_rgba_bytes": rgba_bytes,
                "decoded_rgba_kb": round(rgba_bytes / 1024.0, 2),
            }
        )

    return {
        "logical_width": logical_width,
        "logical_height": logical_height,
        "variant_count": len(variants),
        "variants": variants,
    }


def generate_css_media_queries(
    include_safe_area: bool = True,
    include_dpr_rules: bool = True,
    breakpoints: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate mobile-first CSS breakpoints and safe-area helper rules."""
    bps = breakpoints if isinstance(breakpoints, list) and breakpoints else DEFAULT_BREAKPOINTS
    ordered = sorted(bps, key=lambda b: int(b.get("min_width", 0)))
    blocks: list[str] = ["/* Mobile-first responsive breakpoint tokens */"]

    for bp in ordered:
        bname = str(bp.get("name") or "bp").strip()
        min_w = max(0, int(bp.get("min_width", 0)))
        cols = max(1, int(bp.get("columns", 4)))
        gutter = max(0, int(bp.get("gutter_px", 16)))
        if min_w == 0:
            blocks.append(
                f":root {{ --grid-cols: {cols}; --grid-gutter: {gutter}px; /* {bname} */ }}"
            )
        else:
            blocks.append(
                f"@media (min-width: {min_w}px) {{\n"
                f"  :root {{ --grid-cols: {cols}; --grid-gutter: {gutter}px; /* {bname} */ }}\n"
                "}"
            )

    if include_safe_area:
        blocks.append(
            ".safe-area-pad {\n"
            "  padding-top: env(safe-area-inset-top, 0px);\n"
            "  padding-right: env(safe-area-inset-right, 0px);\n"
            "  padding-bottom: env(safe-area-inset-bottom, 0px);\n"
            "  padding-left: env(safe-area-inset-left, 0px);\n"
            "}"
        )

    if include_dpr_rules:
        blocks.append(
            "@media (min-resolution: 2dppx) {\n"
            "  .hairline-border { border-width: 0.5px; }\n"
            "}\n"
            "@media (min-resolution: 3dppx) {\n"
            "  .asset-hint { --preferred-dpr: 3; }\n"
            "}"
        )

    return {
        "breakpoint_count": len(ordered),
        "include_safe_area": bool(include_safe_area),
        "include_dpr_rules": bool(include_dpr_rules),
        "css": "\n\n".join(blocks) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "list_device_viewports":
        return list_device_viewports(
            category=args.get("category"),
            min_width=args.get("min_width"),
            max_width=args.get("max_width"),
        )
    if name == "classify_viewport_breakpoint":
        return classify_viewport_breakpoint(
            width=args["width"],
            height=args["height"],
            dpr=args.get("dpr", 2.0),
            insets=args.get("insets"),
        )
    if name == "compute_dpr_asset_matrix":
        return compute_dpr_asset_matrix(
            logical_width=args["logical_width"],
            logical_height=args["logical_height"],
            scales=args.get("scales"),
        )
    if name == "generate_css_media_queries":
        return generate_css_media_queries(
            include_safe_area=args.get("include_safe_area", True),
            include_dpr_rules=args.get("include_dpr_rules", True),
            breakpoints=args.get("breakpoints"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mobile Device Viewport & Safe-Area Catalog CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
