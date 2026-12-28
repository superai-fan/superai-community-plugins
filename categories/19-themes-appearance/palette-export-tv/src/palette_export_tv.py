"""Pure-stdlib multi-format color palette exporter (CSS/SCSS/JSON/Tailwind/ASE-Text/Markdown)."""

from __future__ import annotations

import argparse
import colorsys
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-palette-export-tv"

SUPPORTED_FORMATS = ("css", "scss", "json", "tailwind", "ase_text", "markdown")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "export_palette",
        "description": "Export a flat or nested hex color palette to css, scss, json, tailwind, ase_text, or markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "palette": {"type": "object", "description": "Flat or nested dict of color names to hex codes."},
                "fmt": {"type": "string", "enum": list(SUPPORTED_FORMATS), "default": "css"},
                "prefix": {"type": "string", "default": "color"},
                "palette_name": {"type": "string", "default": "Theme Palette"},
            },
            "required": ["palette"],
        },
    },
    {
        "name": "export_all_formats",
        "description": "Compile a palette into all six supported output formats simultaneously.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "palette": {"type": "object"},
                "prefix": {"type": "string", "default": "color"},
                "palette_name": {"type": "string", "default": "Theme Palette"},
            },
            "required": ["palette"],
        },
    },
    {
        "name": "map_semantic_roles",
        "description": "Map raw palette colors onto semantic UI roles using luminance and saturation heuristics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "palette": {"type": "object"},
            },
            "required": ["palette"],
        },
    },
    {
        "name": "inspect_palette_table",
        "description": "Compute RGB, HSL, relative luminance, and best contrasting ink for each swatch.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "palette": {"type": "object"},
            },
            "required": ["palette"],
        },
    },
]


def _normalize_hex(raw: Any, key: str) -> str:
    if not isinstance(raw, str):
        raise ValueError(f"Palette entry {key!r} must be a hex string.")
    cleaned = raw.strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", cleaned):
        return f"#{cleaned[1]*2}{cleaned[2]*2}{cleaned[3]*2}"
    if re.fullmatch(r"#[0-9a-f]{6}", cleaned):
        return cleaned
    raise ValueError(f"Invalid hex color for {key!r}: {raw!r}")


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    return (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))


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


def _rgb_to_hsl(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    h, l, s = colorsys.rgb_to_hls(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    return (int(round(h * 360.0)) % 360, int(round(s * 100.0)), int(round(l * 100.0)))


def _slug_part(raw: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", str(raw).strip()).strip("-").lower() or "swatch"


def _flatten_palette(node: dict[str, Any], path: tuple[str, ...] = ()) -> list[tuple[tuple[str, ...], str]]:
    if not isinstance(node, dict) or not node:
        raise ValueError("palette must be a non-empty JSON object.")
    entries: list[tuple[tuple[str, ...], str]] = []
    for key, val in node.items():
        if str(key).startswith("$"):
            continue
        cur_path = path + (_slug_part(key),)
        if isinstance(val, dict):
            if "$value" in val:
                entries.append((cur_path, _normalize_hex(val["$value"], ".".join(cur_path))))
            else:
                entries.extend(_flatten_palette(val, cur_path))
        else:
            entries.append((cur_path, _normalize_hex(val, ".".join(cur_path))))
    if not entries:
        raise ValueError("palette contains no valid hex color entries.")
    return entries


def _build_nested(entries: list[tuple[tuple[str, ...], str]], dtcg: bool = False) -> dict[str, Any]:
    root: dict[str, Any] = {}
    for parts, hex_val in entries:
        cur = root
        for part in parts[:-1]:
            cur = cur.setdefault(part, {})
        leaf = parts[-1]
        cur[leaf] = {"$value": hex_val, "$type": "color"} if dtcg else hex_val
    return root


def inspect_palette_table(palette: dict[str, Any]) -> dict[str, Any]:
    """Return RGB, HSL, luminance, and recommended ink color for every swatch."""
    entries = _flatten_palette(palette)
    rows: list[dict[str, Any]] = []
    for parts, hex_val in entries:
        rgb = _hex_to_rgb(hex_val)
        hsl = _rgb_to_hsl(rgb)
        lum = _relative_luminance(rgb)
        r_white = _contrast_ratio("#ffffff", hex_val)
        r_dark = _contrast_ratio("#0f172a", hex_val)
        best_ink = "#ffffff" if r_white >= r_dark else "#0f172a"
        rows.append({
            "name": ".".join(parts),
            "hex": hex_val,
            "rgb": list(rgb),
            "hsl": list(hsl),
            "luminance": round(lum, 4),
            "recommended_ink": best_ink,
            "ink_contrast": max(r_white, r_dark),
        })
    return {"count": len(rows), "swatches": rows}


def export_palette(
    palette: dict[str, Any],
    fmt: str = "css",
    prefix: str = "color",
    palette_name: str = "Theme Palette",
) -> dict[str, Any]:
    """Compile a palette dictionary into the requested format string."""
    fmt_key = fmt.strip().lower()
    if fmt_key not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported format {fmt!r}; choose from {SUPPORTED_FORMATS}.")
    safe_prefix = _slug_part(prefix)
    entries = _flatten_palette(palette)

    if fmt_key == "css":
        lines = [":root {"]
        for parts, hex_val in entries:
            var_name = f"--{safe_prefix}-{'-'.join(parts)}"
            lines.append(f"  {var_name}: {hex_val};")
        lines.append("}")
        output = "\n".join(lines)
    elif fmt_key == "scss":
        map_name = safe_prefix.replace("-", "_")
        lines = [f"${map_name}_palette: ("]
        for parts, hex_val in entries:
            key = "-".join(parts)
            lines.append(f'  "{key}": {hex_val},')
        lines.append(");")
        output = "\n".join(lines)
    elif fmt_key == "json":
        output = json.dumps(_build_nested(entries, dtcg=True), ensure_ascii=False, indent=2)
    elif fmt_key == "tailwind":
        nested = _build_nested(entries, dtcg=False)
        output = "export default " + json.dumps({"theme": {"extend": {"colors": nested}}}, ensure_ascii=False, indent=2) + ";"
    elif fmt_key == "ase_text":
        lines = [f"ASE-TEXT v1 | Palette: {palette_name}", "NAME | MODEL | R | G | B | HEX"]
        for parts, hex_val in entries:
            r, g, b = _hex_to_rgb(hex_val)
            lines.append(f"{'.'.join(parts)} | RGB | {r / 255.0:.4f} | {g / 255.0:.4f} | {b / 255.0:.4f} | {hex_val.upper()}")
        output = "\n".join(lines)
    else:
        table = inspect_palette_table(palette)["swatches"]
        lines = [
            f"# {palette_name}",
            "",
            "| Token | Hex | RGB | HSL | Ink |",
            "| --- | --- | --- | --- | --- |",
        ]
        for row in table:
            rgb_s = f"rgb({row['rgb'][0]}, {row['rgb'][1]}, {row['rgb'][2]})"
            hsl_s = f"hsl({row['hsl'][0]}, {row['hsl'][1]}%, {row['hsl'][2]}%)"
            lines.append(f"| `{row['name']}` | `{row['hex']}` | `{rgb_s}` | `{hsl_s}` | `{row['recommended_ink']}` |")
        output = "\n".join(lines)

    return {
        "plugin_id": PLUGIN_ID,
        "format": fmt_key,
        "color_count": len(entries),
        "output": output,
    }


def export_all_formats(
    palette: dict[str, Any],
    prefix: str = "color",
    palette_name: str = "Theme Palette",
) -> dict[str, Any]:
    """Export a palette into all six supported formats in one call."""
    entries = _flatten_palette(palette)
    formats = {
        fmt: export_palette(palette, fmt=fmt, prefix=prefix, palette_name=palette_name)["output"]
        for fmt in SUPPORTED_FORMATS
    }
    return {
        "plugin_id": PLUGIN_ID,
        "color_count": len(entries),
        "keys": [".".join(p) for p, _ in entries],
        "formats": formats,
    }


def map_semantic_roles(palette: dict[str, Any]) -> dict[str, Any]:
    """Assign raw palette swatches to semantic UI roles via luminance and saturation."""
    rows = inspect_palette_table(palette)["swatches"]
    by_lum = sorted(rows, key=lambda r: r["luminance"])
    darkest = by_lum[0]
    lightest = by_lum[-1]
    by_sat = sorted(rows, key=lambda r: r["hsl"][1], reverse=True)
    primary = by_sat[0]
    mid_candidates = [r for r in by_lum if r["name"] not in {darkest["name"], lightest["name"]}]
    muted = min(mid_candidates, key=lambda r: r["hsl"][1]) if mid_candidates else darkest
    elevated = by_lum[-2] if len(by_lum) >= 2 else lightest

    roles = {
        "surface": lightest["hex"],
        "surface_elevated": elevated["hex"],
        "text": darkest["hex"],
        "text_muted": muted["hex"],
        "border": muted["hex"],
        "primary": primary["hex"],
        "on_primary": primary["recommended_ink"],
    }
    return {
        "swatch_count": len(rows),
        "roles": roles,
        "text_surface_contrast": _contrast_ratio(roles["text"], roles["surface"]),
        "source_mapping": {
            "surface": lightest["name"],
            "surface_elevated": elevated["name"],
            "text": darkest["name"],
            "text_muted": muted["name"],
            "primary": primary["name"],
        },
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for palette-export-tv."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "export_palette":
        return export_palette(
            palette=args["palette"],
            fmt=args.get("fmt", "css"),
            prefix=args.get("prefix", "color"),
            palette_name=args.get("palette_name", "Theme Palette"),
        )
    if name == "export_all_formats":
        return export_all_formats(
            palette=args["palette"],
            prefix=args.get("prefix", "color"),
            palette_name=args.get("palette_name", "Theme Palette"),
        )
    if name == "map_semantic_roles":
        return map_semantic_roles(palette=args["palette"])
    if name == "inspect_palette_table":
        return inspect_palette_table(palette=args["palette"])
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-format color palette exporter CLI")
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
