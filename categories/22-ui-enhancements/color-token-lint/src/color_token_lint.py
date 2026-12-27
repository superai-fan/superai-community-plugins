"""Pure-stdlib hardcoded color scanner, perceptual token mapper, and theme-leak linter."""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-color-token-lint"

_NAMED_COLORS: dict[str, str] = {
    "white": "#ffffff",
    "black": "#000000",
    "red": "#ff0000",
    "green": "#008000",
    "blue": "#0000ff",
    "yellow": "#ffff00",
    "orange": "#ffa500",
    "purple": "#800080",
    "gray": "#808080",
    "grey": "#808080",
    "silver": "#c0c0c0",
    "navy": "#000080",
    "teal": "#008080",
    "cyan": "#00ffff",
    "magenta": "#ff00ff",
    "maroon": "#800000",
    "olive": "#808000",
    "lime": "#00ff00",
    "pink": "#ffc0cb",
}

_COLOR_PROPS = r"(?:color|background(?:-color)?|border(?:-[a-z]+)?(?:-color)?|outline(?:-color)?|fill|stroke|box-shadow|text-decoration-color|caret-color|accent-color)"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_hardcoded_colors",
        "description": "Scan CSS or HTML for hardcoded hex, rgb(), hsl(), and named colors outside :root tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "map_colors_to_tokens",
        "description": "Map raw color strings to their nearest design token using perceptual RGB distance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "colors": {"type": "array", "items": {"type": "string"}},
                "tokens": {"type": "object"},
                "max_distance": {"type": "number", "default": 40.0},
            },
            "required": ["colors", "tokens"],
        },
    },
    {
        "name": "audit_theme_readiness",
        "description": "Score theme-token adoption and flag dark-mode neutral color leaks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "tokens": {"type": "object", "default": {}},
            },
            "required": ["source"],
        },
    },
    {
        "name": "rewrite_colors_to_tokens",
        "description": "Replace hardcoded color literals with var(--token) within a max perceptual distance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "tokens": {"type": "object"},
                "max_distance": {"type": "number", "default": 20.0},
            },
            "required": ["source", "tokens"],
        },
    },
]


def _parse_color_to_rgb(raw: str) -> tuple[int, int, int] | None:
    text = raw.strip().lower()
    if text in _NAMED_COLORS:
        text = _NAMED_COLORS[text]
    if text.startswith("#"):
        hx = text[1:]
        if len(hx) == 3 and re.fullmatch(r"[0-9a-f]{3}", hx):
            hx = "".join(c * 2 for c in hx)
        elif len(hx) == 4 and re.fullmatch(r"[0-9a-f]{4}", hx):
            hx = "".join(c * 2 for c in hx[:3])
        elif len(hx) == 8 and re.fullmatch(r"[0-9a-f]{8}", hx):
            hx = hx[:6]
        if re.fullmatch(r"[0-9a-f]{6}", hx):
            return int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
        return None
    rgb_m = re.fullmatch(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})(?:\s*,\s*[\d.]+)?\s*\)", text)
    if rgb_m:
        return tuple(max(0, min(255, int(v))) for v in rgb_m.groups())  # type: ignore[return-value]
    hsl_m = re.fullmatch(r"hsla?\(\s*([\d.]+)\s*,\s*([\d.]+)%\s*,\s*([\d.]+)%(?:\s*,\s*[\d.]+)?\s*\)", text)
    if hsl_m:
        h = (float(hsl_m.group(1)) % 360.0) / 360.0
        s = max(0.0, min(1.0, float(hsl_m.group(2)) / 100.0))
        l = max(0.0, min(1.0, float(hsl_m.group(3)) / 100.0))
        r, g, b = colorsys.hls_to_rgb(h, l, s)
        return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))
    return None


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _redmean_distance(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    rmean = (c1[0] + c2[0]) / 2.0
    dr = c1[0] - c2[0]
    dg = c1[1] - c2[1]
    db = c1[2] - c2[2]
    return math.sqrt(((2.0 + rmean / 256.0) * dr * dr) + (4.0 * dg * dg) + ((2.0 + (255.0 - rmean) / 256.0) * db * db))


def _mask_root_blocks(source: str) -> str:
    return re.sub(r":root\s*\{[^}]*\}", lambda m: " " * len(m.group(0)), source, flags=re.IGNORECASE | re.DOTALL)


def scan_hardcoded_colors(source: str) -> dict[str, Any]:
    """Scan CSS/HTML text for raw color literals outside :root definitions."""
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    masked = _mask_root_blocks(source)
    findings: list[dict[str, Any]] = []
    var_usages = len(re.findall(r"var\(\s*--[A-Za-z0-9_-]+", masked))

    for lineno, line in enumerate(masked.splitlines(), start=1):
        # Skip custom property declarations like --brand: #123456
        if re.match(r"^\s*--[A-Za-z0-9_-]+[ \t]*:", line):
            continue
        for hx in re.findall(r"#[0-9a-fA-F]{3,8}\b", line):
            rgb = _parse_color_to_rgb(hx)
            if rgb is not None:
                findings.append({"line": lineno, "raw": hx, "kind": "hex", "normalized_hex": _rgb_to_hex(rgb)})
        for fn in re.findall(r"(?:rgba?|hsla?)\([^)]*\)", line, flags=re.IGNORECASE):
            rgb = _parse_color_to_rgb(fn)
            if rgb is not None:
                findings.append({"line": lineno, "raw": fn, "kind": "function", "normalized_hex": _rgb_to_hex(rgb)})
        for m in re.finditer(rf"{_COLOR_PROPS}[ \t]*:[ \t]*([A-Za-z]+)\b", line, flags=re.IGNORECASE):
            word = m.group(1).lower()
            if word in _NAMED_COLORS:
                findings.append({"line": lineno, "raw": word, "kind": "named", "normalized_hex": _NAMED_COLORS[word]})

    unique_hex = sorted({f["normalized_hex"] for f in findings})
    return {
        "hardcoded_count": len(findings),
        "var_usage_count": var_usages,
        "unique_colors": unique_hex,
        "findings": findings,
    }


def map_colors_to_tokens(
    colors: list[str],
    tokens: dict[str, str],
    max_distance: float = 40.0,
) -> dict[str, Any]:
    """Map raw color literals to nearest semantic design tokens."""
    if not isinstance(colors, list) or not isinstance(tokens, dict) or not tokens:
        raise ValueError("colors must be a list and tokens must be a non-empty object")
    parsed_tokens: list[tuple[str, str, tuple[int, int, int]]] = []
    for name, val in tokens.items():
        rgb = _parse_color_to_rgb(str(val))
        if rgb is not None:
            tok_name = name if name.startswith("--") else f"--{name}"
            parsed_tokens.append((tok_name, _rgb_to_hex(rgb), rgb))
    if not parsed_tokens:
        raise ValueError("No valid hex/rgb/hsl token colors found")

    mappings: list[dict[str, Any]] = []
    for col in colors:
        rgb = _parse_color_to_rgb(str(col))
        if rgb is None:
            mappings.append({"input": col, "matched_token": None, "distance": None, "within_threshold": False})
            continue
        best_tok, best_hex, best_dist = min(
            ((n, hx, _redmean_distance(rgb, trgb)) for n, hx, trgb in parsed_tokens),
            key=lambda item: item[2],
        )
        rounded_dist = round(best_dist, 2)
        mappings.append(
            {
                "input": col,
                "normalized_hex": _rgb_to_hex(rgb),
                "matched_token": best_tok,
                "token_hex": best_hex,
                "distance": rounded_dist,
                "exact": rounded_dist == 0.0,
                "within_threshold": rounded_dist <= max_distance,
            }
        )

    return {
        "max_distance": max_distance,
        "mapped_count": sum(1 for m in mappings if m["within_threshold"]),
        "mappings": mappings,
    }


def audit_theme_readiness(source: str, tokens: dict[str, str] | None = None) -> dict[str, Any]:
    """Score CSS/HTML theme-token adoption and flag neutral dark-mode leaks."""
    scan = scan_hardcoded_colors(source)
    hc = scan["hardcoded_count"]
    vu = scan["var_usage_count"]
    total = hc + vu
    adoption_pct = round((vu / total) * 100.0, 1) if total > 0 else 100.0

    neutral_leaks = [
        f for f in scan["findings"]
        if f["normalized_hex"] in {"#ffffff", "#000000"}
    ]
    suggestions: list[dict[str, Any]] = []
    if tokens and scan["unique_colors"]:
        mapped = map_colors_to_tokens(scan["unique_colors"], tokens, max_distance=45.0)
        suggestions = [m for m in mapped["mappings"] if m["within_threshold"]]

    score = adoption_pct
    if neutral_leaks:
        score = max(0.0, score - min(20.0, len(neutral_leaks) * 5.0))
    return {
        "score": round(score, 1),
        "adoption_pct": adoption_pct,
        "ready": hc == 0,
        "hardcoded_count": hc,
        "var_usage_count": vu,
        "neutral_leak_count": len(neutral_leaks),
        "neutral_leaks": neutral_leaks,
        "token_suggestions": suggestions,
    }


def rewrite_colors_to_tokens(
    source: str,
    tokens: dict[str, str],
    max_distance: float = 20.0,
) -> dict[str, Any]:
    """Replace hardcoded colors outside :root with var(--token) when close enough."""
    if not isinstance(source, str) or not isinstance(tokens, dict) or not tokens:
        raise ValueError("source must be a string and tokens must be a non-empty object")
    parsed_tokens: list[tuple[str, tuple[int, int, int]]] = []
    for name, val in tokens.items():
        rgb = _parse_color_to_rgb(str(val))
        if rgb is not None:
            parsed_tokens.append((name if name.startswith("--") else f"--{name}", rgb))

    replacements = 0

    def replace_match(match: re.Match[str]) -> str:
        nonlocal replacements
        raw = match.group(0)
        rgb = _parse_color_to_rgb(raw)
        if rgb is None or not parsed_tokens:
            return raw
        best_tok, best_dist = min(
            ((n, _redmean_distance(rgb, trgb)) for n, trgb in parsed_tokens),
            key=lambda item: item[1],
        )
        if best_dist <= max_distance:
            replacements += 1
            return f"var({best_tok})"
        return raw

    # Preserve :root blocks verbatim while rewriting subsequent sections
    root_blocks: list[str] = []

    def stash_root(match: re.Match[str]) -> str:
        idx = len(root_blocks)
        root_blocks.append(match.group(0))
        return f"__ROOT_BLOCK_{idx}__"

    working = re.sub(r":root\s*\{[^}]*\}", stash_root, source, flags=re.IGNORECASE | re.DOTALL)
    working = re.sub(r"#[0-9a-fA-F]{3,8}\b", replace_match, working)
    working = re.sub(r"(?:rgba?|hsla?)\([^)]*\)", replace_match, working, flags=re.IGNORECASE)

    for idx, block in enumerate(root_blocks):
        working = working.replace(f"__ROOT_BLOCK_{idx}__", block)

    return {
        "replacement_count": replacements,
        "rewritten_source": working,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-color-token-lint."""
    args = arguments or {}
    if name == "scan_hardcoded_colors":
        if "source" not in args:
            raise ValueError("Missing required argument: source")
        return scan_hardcoded_colors(str(args["source"]))
    if name == "map_colors_to_tokens":
        if "colors" not in args or "tokens" not in args:
            raise ValueError("Missing required arguments: colors, tokens")
        return map_colors_to_tokens(args["colors"], args["tokens"], max_distance=float(args.get("max_distance", 40.0)))
    if name == "audit_theme_readiness":
        if "source" not in args:
            raise ValueError("Missing required argument: source")
        return audit_theme_readiness(str(args["source"]), tokens=args.get("tokens"))
    if name == "rewrite_colors_to_tokens":
        if "source" not in args or "tokens" not in args:
            raise ValueError("Missing required arguments: source, tokens")
        return rewrite_colors_to_tokens(str(args["source"]), args["tokens"], max_distance=float(args.get("max_distance", 20.0)))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hardcoded Color & Theme-Leak HTML/CSS Linter")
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
