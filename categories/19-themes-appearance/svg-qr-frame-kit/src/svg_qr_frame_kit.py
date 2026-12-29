"""Pure-stdlib branded call-to-action QR code frame SVG generator & quiet-zone validator."""

from __future__ import annotations

import argparse
import html
import json
import random
import re
import sys
from typing import Any

PLUGIN_ID = "superai-svg-qr-frame-kit"

FRAME_STYLES: dict[str, str] = {
    "card": "Rounded card frame with brand header border and bottom CTA pill.",
    "badge_bottom": "Solid accent bottom ribbon with bold scan-me caption.",
    "badge_top": "Solid accent top ribbon ideal for poster corners and print badges.",
    "minimal": "Clean crisp quiet-zone border with subtle caption below.",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_qr_frame_svg",
        "description": "Wrap a binary QR matrix inside a zero-CDN branded SVG call-to-action frame.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array", "description": "Square matrix of 0/1 ints or '0'/'1' strings."},
                "cta_text": {"type": "string", "default": "SCAN ME"},
                "style": {"type": "string", "enum": list(FRAME_STYLES), "default": "card"},
                "brand_color": {"type": "string", "default": "#4f46e5"},
                "fg_color": {"type": "string", "default": "#0f172a"},
                "bg_color": {"type": "string", "default": "#ffffff"},
                "module_px": {"type": "integer", "default": 8},
                "quiet_zone": {"type": "integer", "default": 4},
                "rounded_modules": {"type": "boolean", "default": False},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "validate_qr_matrix",
        "description": "Validate QR matrix squareness, binary values, quiet-zone width, and contrast ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "quiet_zone": {"type": "integer", "default": 4},
                "fg_color": {"type": "string", "default": "#0f172a"},
                "bg_color": {"type": "string", "default": "#ffffff"},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "list_frame_styles",
        "description": "List available branded QR frame SVG layout presets.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "make_sample_qr_matrix",
        "description": "Generate a deterministic sample binary matrix with corner finder patterns for layout previews.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "size": {"type": "integer", "default": 21},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
]


def _validate_hex(color: str) -> str:
    cleaned = str(color).strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", cleaned):
        return f"#{cleaned[1]*2}{cleaned[2]*2}{cleaned[3]*2}"
    if re.fullmatch(r"#[0-9a-f]{6}", cleaned):
        return cleaned
    raise ValueError(f"Invalid hex color: {color!r}")


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    norm = _validate_hex(color)
    return (int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16))


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    out: list[float] = []
    for ch in rgb:
        s = ch / 255.0
        out.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def _contrast_ratio(hex_a: str, hex_b: str) -> float:
    la = _relative_luminance(_hex_to_rgb(hex_a))
    lb = _relative_luminance(_hex_to_rgb(hex_b))
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _normalize_matrix(matrix: Any) -> list[list[int]]:
    if not isinstance(matrix, list) or not matrix:
        raise ValueError("matrix must be a non-empty square 2D list.")
    rows: list[list[int]] = []
    expected_len = len(matrix)
    for r_idx, row in enumerate(matrix):
        if isinstance(row, str):
            cells = [1 if ch in {"1", "#", "X", "x"} else (0 if ch in {"0", ".", " "} else -1) for ch in row.strip()]
        elif isinstance(row, list):
            cells = []
            for v in row:
                if v in (0, 1, False, True):
                    cells.append(1 if v else 0)
                elif isinstance(v, str) and v.strip() in {"0", "1"}:
                    cells.append(int(v.strip()))
                else:
                    cells.append(-1)
        else:
            raise ValueError(f"Row {r_idx} must be a list or string.")
        if -1 in cells:
            raise ValueError(f"Row {r_idx} contains non-binary module values.")
        if len(cells) != expected_len:
            raise ValueError("matrix must be strictly square (rows == cols).")
        rows.append(cells)
    if expected_len < 5:
        raise ValueError("matrix size must be at least 5x5.")
    return rows


def list_frame_styles() -> dict[str, Any]:
    """Return all available QR CTA frame styles."""
    return {
        "count": len(FRAME_STYLES),
        "styles": [{"style": k, "description": v} for k, v in FRAME_STYLES.items()],
    }


def make_sample_qr_matrix(size: int = 21, seed: int = 42) -> dict[str, Any]:
    """Generate a deterministic finder-patterned demo matrix for frame previews."""
    if size < 17 or size > 65:
        raise ValueError("size must be between 17 and 65.")
    grid = [[0 for _ in range(size)] for _ in range(size)]
    rng = random.Random(seed)

    def _finder(r0: int, c0: int) -> None:
        for dr in range(7):
            for dc in range(7):
                border = dr in (0, 6) or dc in (0, 6)
                center = 2 <= dr <= 4 and 2 <= dc <= 4
                grid[r0 + dr][c0 + dc] = 1 if (border or center) else 0

    _finder(0, 0)
    _finder(0, size - 7)
    _finder(size - 7, 0)
    for r in range(size):
        for c in range(size):
            in_tl = r < 8 and c < 8
            in_tr = r < 8 and c >= size - 8
            in_bl = r >= size - 8 and c < 8
            if not (in_tl or in_tr or in_bl):
                grid[r][c] = 1 if rng.random() < 0.48 else 0
    return {"size": size, "seed": seed, "matrix": grid}


def validate_qr_matrix(
    matrix: Any,
    quiet_zone: int = 4,
    fg_color: str = "#0f172a",
    bg_color: str = "#ffffff",
) -> dict[str, Any]:
    """Validate matrix dimensions, quiet zone width, dark module density, and contrast."""
    grid = _normalize_matrix(matrix)
    fg = _validate_hex(fg_color)
    bg = _validate_hex(bg_color)
    size = len(grid)
    dark_count = sum(sum(row) for row in grid)
    density = round(dark_count / (size * size), 3)
    contrast = _contrast_ratio(fg, bg)
    fg_lum = _relative_luminance(_hex_to_rgb(fg))
    bg_lum = _relative_luminance(_hex_to_rgb(bg))
    warnings: list[str] = []
    if quiet_zone < 4:
        warnings.append(f"Quiet zone {quiet_zone} modules is below the recommended minimum of 4 modules.")
    if contrast < 4.5:
        warnings.append(f"Foreground/background contrast {contrast}:1 is below 4.5:1; scanners may struggle.")
    if fg_lum > bg_lum:
        warnings.append("Inverted QR polarity (light modules on dark background) may fail on legacy scanners.")
    if density < 0.15 or density > 0.85:
        warnings.append(f"Module dark density {density:.2f} looks unusual for standard QR codes.")
    return {
        "valid": quiet_zone >= 4 and contrast >= 4.5,
        "size": size,
        "quiet_zone": quiet_zone,
        "dark_density": density,
        "contrast_ratio": contrast,
        "warnings": warnings,
    }


def render_qr_frame_svg(
    matrix: Any,
    cta_text: str = "SCAN ME",
    style: str = "card",
    brand_color: str = "#4f46e5",
    fg_color: str = "#0f172a",
    bg_color: str = "#ffffff",
    module_px: int = 8,
    quiet_zone: int = 4,
    rounded_modules: bool = False,
) -> dict[str, Any]:
    """Render a zero-CDN branded SVG call-to-action QR frame card."""
    if style not in FRAME_STYLES:
        raise ValueError(f"style must be one of {sorted(FRAME_STYLES)}, got {style!r}")
    if module_px < 2 or module_px > 32:
        raise ValueError("module_px must be between 2 and 32.")
    if quiet_zone < 0 or quiet_zone > 12:
        raise ValueError("quiet_zone must be between 0 and 12.")
    grid = _normalize_matrix(matrix)
    brand = _validate_hex(brand_color)
    fg = _validate_hex(fg_color)
    bg = _validate_hex(bg_color)
    validation = validate_qr_matrix(grid, quiet_zone=quiet_zone, fg_color=fg, bg_color=bg)

    size = len(grid)
    qr_px = (size + 2 * quiet_zone) * module_px
    pad = 16
    band_h = 44
    total_w = qr_px + pad * 2
    total_h = qr_px + pad * 2 + band_h

    qr_x = pad
    qr_y = pad + band_h if style == "badge_top" else pad
    band_y = pad if style == "badge_top" else pad + qr_px

    cta_fg = "#ffffff" if _contrast_ratio("#ffffff", brand) >= _contrast_ratio("#0f172a", brand) else "#0f172a"
    safe_cta = html.escape((cta_text or "SCAN ME").strip())

    # Emit module rects
    mod_rx = f' rx="{round(module_px * 0.3, 2):g}"' if rounded_modules else ""
    rects: list[str] = []
    for r in range(size):
        for c in range(size):
            if grid[r][c] == 1:
                x = qr_x + (c + quiet_zone) * module_px
                y = qr_y + (r + quiet_zone) * module_px
                rects.append(f'<rect x="{x}" y="{y}" width="{module_px}" height="{module_px}"{mod_rx} fill="{fg}"/>')

    if style == "card":
        frame_bg = (
            f'<rect x="1" y="1" width="{total_w - 2}" height="{total_h - 2}" rx="18" '
            f'fill="{bg}" stroke="{brand}" stroke-width="3"/>'
        )
        pill_w = max(120, min(qr_px, int(len(cta_text) * 12 + 48)))
        pill_x = (total_w - pill_w) / 2.0
        cta_el = (
            f'<rect x="{pill_x:g}" y="{band_y + 6}" width="{pill_w}" height="32" rx="16" fill="{brand}"/>'
            f'<text x="{total_w / 2:g}" y="{band_y + 22}" fill="{cta_fg}" text-anchor="middle" '
            f'dominant-baseline="central" font-family="system-ui,sans-serif" font-size="14" '
            f'font-weight="700" letter-spacing="0.06em">{safe_cta}</text>'
        )
    elif style in {"badge_bottom", "badge_top"}:
        frame_bg = (
            f'<rect x="1" y="1" width="{total_w - 2}" height="{total_h - 2}" rx="14" '
            f'fill="{bg}" stroke="{brand}" stroke-width="3"/>'
        )
        ribbon_y = 0 if style == "badge_top" else total_h - band_h - pad // 2
        cta_el = (
            f'<rect x="0" y="{ribbon_y}" width="{total_w}" height="{band_h + pad // 2}" rx="12" fill="{brand}"/>'
            f'<text x="{total_w / 2:g}" y="{ribbon_y + (band_h + pad // 2) / 2:g}" fill="{cta_fg}" '
            f'text-anchor="middle" dominant-baseline="central" font-family="system-ui,sans-serif" '
            f'font-size="15" font-weight="700" letter-spacing="0.06em">{safe_cta}</text>'
        )
    else:
        frame_bg = (
            f'<rect x="1" y="1" width="{total_w - 2}" height="{total_h - 2}" rx="8" '
            f'fill="{bg}" stroke="#cbd5e1" stroke-width="2"/>'
        )
        cta_el = (
            f'<text x="{total_w / 2:g}" y="{band_y + 20}" fill="{fg}" text-anchor="middle" '
            f'dominant-baseline="central" font-family="system-ui,sans-serif" font-size="13" '
            f'font-weight="600">{safe_cta}</text>'
        )

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_w} {total_h}" '
        f'width="{total_w}" height="{total_h}" role="img" aria-label="{safe_cta}">'
        f"<title>{safe_cta}</title>"
        f"{frame_bg}"
        f'<rect x="{qr_x}" y="{qr_y}" width="{qr_px}" height="{qr_px}" rx="6" fill="{bg}"/>'
        + "".join(rects)
        + f"{cta_el}</svg>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "style": style,
        "width": total_w,
        "height": total_h,
        "module_count": len(rects),
        "validation": validation,
        "svg": svg,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for svg-qr-frame-kit."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "render_qr_frame_svg":
        return render_qr_frame_svg(
            matrix=args["matrix"],
            cta_text=args.get("cta_text", "SCAN ME"),
            style=args.get("style", "card"),
            brand_color=args.get("brand_color", "#4f46e5"),
            fg_color=args.get("fg_color", "#0f172a"),
            bg_color=args.get("bg_color", "#ffffff"),
            module_px=int(args.get("module_px", 8)),
            quiet_zone=int(args.get("quiet_zone", 4)),
            rounded_modules=bool(args.get("rounded_modules", False)),
        )
    if name == "validate_qr_matrix":
        return validate_qr_matrix(
            matrix=args["matrix"],
            quiet_zone=int(args.get("quiet_zone", 4)),
            fg_color=args.get("fg_color", "#0f172a"),
            bg_color=args.get("bg_color", "#ffffff"),
        )
    if name == "list_frame_styles":
        return list_frame_styles()
    if name == "make_sample_qr_matrix":
        return make_sample_qr_matrix(
            size=int(args.get("size", 21)),
            seed=int(args.get("seed", 42)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Branded CTA QR frame SVG kit CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON and exit.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
