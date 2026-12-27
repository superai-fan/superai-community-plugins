"""Offline CSS hardcoded-color extractor, clusterer, and custom-property token consolidator."""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-color-tokens"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_VAR_BLOCK_RE = re.compile(r"var\([^)]*\)", re.IGNORECASE)
_CUSTOM_PROP_DECL_RE = re.compile(r"--[a-zA-Z0-9_-]+\s*:\s*[^;}\n]+")
_HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})\b")
_RGB_RE = re.compile(r"\brgba?\(\s*([^)]+)\)", re.IGNORECASE)
_HSL_RE = re.compile(r"\bhsla?\(\s*([^)]+)\)", re.IGNORECASE)
_PROP_LINE_RE = re.compile(r"([a-zA-Z-]+)\s*:\s*([^;{}]+)")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_css_colors",
        "description": "Extract hardcoded hex, rgb/rgba, and hsl/hsla color literals from CSS with counts and normalized hex.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "ignore_custom_props": {"type": "boolean"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "cluster_similar_colors",
        "description": "Cluster near-identical CSS colors by RGB Euclidean distance to detect accidental palette drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "distance_threshold": {"type": "number"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "propose_color_tokens",
        "description": "Generate CSS custom-property token definitions (:root) and literal-to-token mappings from clustered colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "prefix": {"type": "string"},
                "distance_threshold": {"type": "number"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "check_color_contrast",
        "description": "Compute WCAG 2.1 contrast ratios and AA/AAA pass status for foreground/background color pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pairs": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"fg": {"type": "string"}, "bg": {"type": "string"}},
                        "required": ["fg", "bg"],
                    },
                }
            },
            "required": ["pairs"],
        },
    },
    {
        "name": "color_tokens_summary",
        "description": "Summarize CSS color consolidation opportunities, proposed tokens, and light/dark contrast notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "prefix": {"type": "string"},
                "distance_threshold": {"type": "number"},
            },
            "required": ["css"],
        },
    },
]


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _parse_alpha(token: str) -> float:
    t = token.strip()
    if t.endswith("%"):
        return _clamp(float(t[:-1]) / 100.0, 0.0, 1.0)
    return _clamp(float(t), 0.0, 1.0)


def _parse_hex(raw: str) -> tuple[int, int, int, float] | None:
    h = raw.lstrip("#").lower()
    if len(h) == 3:
        r, g, b = (int(c * 2, 16) for c in h)
        return (r, g, b, 1.0)
    if len(h) == 4:
        r, g, b, a = (int(c * 2, 16) for c in h)
        return (r, g, b, round(a / 255.0, 3))
    if len(h) == 6:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0)
    if len(h) == 8:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), round(int(h[6:8], 16) / 255.0, 3))
    return None


def _parse_rgb_channel(token: str) -> int:
    t = token.strip()
    if t.endswith("%"):
        return int(round(_clamp(float(t[:-1]) / 100.0, 0.0, 1.0) * 255))
    return int(round(_clamp(float(t), 0.0, 255.0)))


def _parse_rgb_body(body: str) -> tuple[int, int, int, float] | None:
    normalized = body.replace("/", " ").replace(",", " ")
    parts = [p for p in normalized.split() if p]
    if len(parts) not in {3, 4}:
        return None
    try:
        r = _parse_rgb_channel(parts[0])
        g = _parse_rgb_channel(parts[1])
        b = _parse_rgb_channel(parts[2])
        a = _parse_alpha(parts[3]) if len(parts) == 4 else 1.0
    except ValueError:
        return None
    return (r, g, b, round(a, 3))


def _parse_hue(token: str) -> float:
    t = token.strip().lower()
    if t.endswith("deg"):
        deg = float(t[:-3])
    elif t.endswith("turn"):
        deg = float(t[:-4]) * 360.0
    elif t.endswith("rad"):
        deg = math.degrees(float(t[:-3]))
    else:
        deg = float(t)
    return (deg % 360.0) / 360.0


def _parse_hsl_body(body: str) -> tuple[int, int, int, float] | None:
    normalized = body.replace("/", " ").replace(",", " ")
    parts = [p for p in normalized.split() if p]
    if len(parts) not in {3, 4}:
        return None
    try:
        h = _parse_hue(parts[0])
        s = _clamp(float(parts[1].rstrip("%")) / 100.0, 0.0, 1.0)
        l = _clamp(float(parts[2].rstrip("%")) / 100.0, 0.0, 1.0)
        a = _parse_alpha(parts[3]) if len(parts) == 4 else 1.0
    except ValueError:
        return None
    r_f, g_f, b_f = colorsys.hls_to_rgb(h, l, s)
    return (int(round(r_f * 255)), int(round(g_f * 255)), int(round(b_f * 255)), round(a, 3))


def _parse_color_literal(text: str) -> tuple[int, int, int, float] | None:
    s = text.strip()
    if s.startswith("#"):
        return _parse_hex(s)
    m_rgb = _RGB_RE.fullmatch(s)
    if m_rgb:
        return _parse_rgb_body(m_rgb.group(1))
    m_hsl = _HSL_RE.fullmatch(s)
    if m_hsl:
        return _parse_hsl_body(m_hsl.group(1))
    return None


def _to_hex(rgba: tuple[int, int, int, float]) -> str:
    r, g, b, a = rgba
    if a < 1.0:
        return f"#{r:02x}{g:02x}{b:02x}{int(round(a * 255)):02x}"
    return f"#{r:02x}{g:02x}{b:02x}"


def _rgb_distance(c1: tuple[int, int, int, float], c2: tuple[int, int, int, float]) -> float:
    return math.sqrt(
        (c1[0] - c2[0]) ** 2
        + (c1[1] - c2[1]) ** 2
        + (c1[2] - c2[2]) ** 2
        + ((c1[3] - c2[3]) * 255.0) ** 2
    )


def _srgb_channel(val: int) -> float:
    c = val / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def _relative_luminance(rgba: tuple[int, int, int, float]) -> float:
    return 0.2126 * _srgb_channel(rgba[0]) + 0.7152 * _srgb_channel(rgba[1]) + 0.0722 * _srgb_channel(rgba[2])


def _contrast_ratio(fg: tuple[int, int, int, float], bg: tuple[int, int, int, float]) -> float:
    l1 = _relative_luminance(fg)
    l2 = _relative_luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _color_family_name(rgba: tuple[int, int, int, float]) -> str:
    r, g, b, _ = rgba
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    if s < 0.12 or l >= 0.96 or l <= 0.06:
        if l >= 0.92:
            return "surface"
        if l <= 0.18:
            return "ink"
        return "neutral"
    deg = h * 360.0
    if deg < 18 or deg >= 340:
        return "red"
    if deg < 45:
        return "orange"
    if deg < 70:
        return "amber"
    if deg < 165:
        return "green"
    if deg < 205:
        return "cyan"
    if deg < 255:
        return "blue"
    if deg < 295:
        return "violet"
    return "pink"


def _scan_colors(css: str, ignore_custom_props: bool = True) -> tuple[list[dict[str, Any]], int]:
    cleaned = _COMMENT_RE.sub("", css)
    cleaned = _VAR_BLOCK_RE.sub("", cleaned)
    if ignore_custom_props:
        cleaned = _CUSTOM_PROP_DECL_RE.sub("", cleaned)

    records: dict[str, dict[str, Any]] = {}
    total_hits = 0

    def add_hit(raw_text: str, rgba: tuple[int, int, int, float], fmt: str, prop: str) -> None:
        nonlocal total_hits
        norm = _to_hex(rgba)
        total_hits += 1
        entry = records.get(norm)
        if entry is None:
            records[norm] = {
                "normalized": norm,
                "rgba": list(rgba),
                "count": 1,
                "formats": {fmt},
                "raw_literals": {raw_text.strip()},
                "properties": {prop},
            }
        else:
            entry["count"] += 1
            entry["formats"].add(fmt)
            entry["raw_literals"].add(raw_text.strip())
            entry["properties"].add(prop)

    for prop_match in _PROP_LINE_RE.finditer(cleaned):
        prop = prop_match.group(1).strip().lower()
        val = prop_match.group(2)
        for hm in _HEX_RE.finditer(val):
            parsed = _parse_hex(hm.group(0))
            if parsed:
                add_hit(hm.group(0), parsed, "hex", prop)
        for rm in _RGB_RE.finditer(val):
            parsed = _parse_rgb_body(rm.group(1))
            if parsed:
                add_hit(rm.group(0), parsed, "rgb", prop)
        for sm in _HSL_RE.finditer(val):
            parsed = _parse_hsl_body(sm.group(1))
            if parsed:
                add_hit(sm.group(0), parsed, "hsl", prop)

    out = []
    for item in sorted(records.values(), key=lambda x: (-x["count"], x["normalized"])):
        out.append(
            {
                "normalized": item["normalized"],
                "rgba": item["rgba"],
                "count": item["count"],
                "formats": sorted(item["formats"]),
                "raw_literals": sorted(item["raw_literals"]),
                "properties": sorted(item["properties"]),
                "family": _color_family_name(tuple(item["rgba"])),
            }
        )
    return out, total_hits


def _build_clusters(colors: list[dict[str, Any]], threshold: float) -> list[dict[str, Any]]:
    clusters: list[dict[str, Any]] = []
    for item in colors:
        rgba = tuple(item["rgba"])
        best_cluster = None
        best_dist = float("inf")
        for cluster in clusters:
            dist = _rgb_distance(rgba, tuple(cluster["canonical_rgba"]))
            if dist <= threshold and dist < best_dist:
                best_dist = dist
                best_cluster = cluster
        if best_cluster is None:
            clusters.append(
                {
                    "canonical_hex": item["normalized"],
                    "canonical_rgba": list(rgba),
                    "family": item["family"],
                    "total_occurrences": item["count"],
                    "members": [
                        {
                            "normalized": item["normalized"],
                            "count": item["count"],
                            "distance": 0.0,
                            "raw_literals": item["raw_literals"],
                        }
                    ],
                }
            )
        else:
            best_cluster["total_occurrences"] += item["count"]
            best_cluster["members"].append(
                {
                    "normalized": item["normalized"],
                    "count": item["count"],
                    "distance": round(best_dist, 2),
                    "raw_literals": item["raw_literals"],
                }
            )
    return clusters


def _extract_css_colors(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    ignore_custom = bool(args.get("ignore_custom_props", True))
    colors, total = _scan_colors(css, ignore_custom_props=ignore_custom)
    return {
        "total_occurrences": total,
        "unique_color_count": len(colors),
        "colors": colors,
    }


def _cluster_similar_colors(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    threshold = float(args.get("distance_threshold", 18.0))
    if threshold < 0 or threshold > 442:
        raise ValueError("distance_threshold must be between 0 and 442")
    colors, total = _scan_colors(css, ignore_custom_props=True)
    clusters = _build_clusters(colors, threshold)
    drift_clusters = [c for c in clusters if len(c["members"]) > 1]
    return {
        "distance_threshold": threshold,
        "total_occurrences": total,
        "unique_color_count": len(colors),
        "cluster_count": len(clusters),
        "drift_cluster_count": len(drift_clusters),
        "clusters": clusters,
    }


def _propose_color_tokens(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    prefix = str(args.get("prefix", "color")).strip().strip("-") or "color"
    threshold = float(args.get("distance_threshold", 18.0))
    if threshold < 0 or threshold > 442:
        raise ValueError("distance_threshold must be between 0 and 442")

    colors, _ = _scan_colors(css, ignore_custom_props=True)
    clusters = _build_clusters(colors, threshold)
    family_seq: dict[str, int] = {}
    tokens: list[dict[str, Any]] = []
    alias_map: dict[str, str] = {}

    for cluster in clusters:
        fam = cluster["family"]
        family_seq[fam] = family_seq.get(fam, 0) + 1
        token_name = f"--{prefix}-{fam}-{family_seq[fam]}"
        tokens.append(
            {
                "token": token_name,
                "value": cluster["canonical_hex"],
                "family": fam,
                "occurrences": cluster["total_occurrences"],
                "merged_variants": len(cluster["members"]),
            }
        )
        for member in cluster["members"]:
            alias_map[member["normalized"]] = f"var({token_name})"
            for raw in member["raw_literals"]:
                alias_map[raw] = f"var({token_name})"

    css_lines = [":root {"]
    for tok in tokens:
        css_lines.append(f"  {tok['token']}: {tok['value']};")
    css_lines.append("}")
    return {
        "token_count": len(tokens),
        "unique_input_colors": len(colors),
        "reduction_count": max(0, len(colors) - len(tokens)),
        "tokens": tokens,
        "alias_map": alias_map,
        "root_css": "\n".join(css_lines),
    }


def _check_color_contrast(args: dict[str, Any]) -> dict[str, Any]:
    pairs = args.get("pairs")
    if not isinstance(pairs, list):
        raise ValueError("pairs must be a list")
    results: list[dict[str, Any]] = []
    for idx, pair in enumerate(pairs, start=1):
        if not isinstance(pair, dict) or "fg" not in pair or "bg" not in pair:
            raise ValueError(f"pair #{idx} must contain fg and bg")
        fg = _parse_color_literal(str(pair["fg"]))
        bg = _parse_color_literal(str(pair["bg"]))
        if fg is None or bg is None:
            raise ValueError(f"pair #{idx} contains invalid color literal")
        ratio = _contrast_ratio(fg, bg)
        results.append(
            {
                "fg": _to_hex(fg),
                "bg": _to_hex(bg),
                "ratio": ratio,
                "aa_normal": ratio >= 4.5,
                "aa_large": ratio >= 3.0,
                "aaa_normal": ratio >= 7.0,
            }
        )
    return {
        "pair_count": len(results),
        "aa_pass_count": sum(1 for r in results if r["aa_normal"]),
        "results": results,
    }


def _color_tokens_summary(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    threshold = float(args.get("distance_threshold", 18.0))
    prefix = str(args.get("prefix", "color")).strip().strip("-") or "color"
    extracted = _extract_css_colors({"css": css})
    clustered = _cluster_similar_colors({"css": css, "distance_threshold": threshold})
    proposed = _propose_color_tokens({"css": css, "prefix": prefix, "distance_threshold": threshold})

    white = (255, 255, 255, 1.0)
    dark = (15, 23, 42, 1.0)
    contrast_notes: list[dict[str, Any]] = []
    for tok in proposed["tokens"][:12]:
        rgba = _parse_hex(tok["value"])
        if rgba is None:
            continue
        on_white = _contrast_ratio(rgba, white)
        on_dark = _contrast_ratio(rgba, dark)
        contrast_notes.append(
            {
                "token": tok["token"],
                "hex": tok["value"],
                "on_white": on_white,
                "on_dark": on_dark,
                "recommended_surface": "dark" if on_dark > on_white else "light",
            }
        )

    uniq = extracted["unique_color_count"]
    savings_ratio = round(proposed["reduction_count"] / uniq, 3) if uniq else 0.0
    recommendations: list[str] = []
    if clustered["drift_cluster_count"] > 0:
        recommendations.append(
            f"Merge {proposed['reduction_count']} near-duplicate color literals across {clustered['drift_cluster_count']} drift cluster(s)."
        )
    if uniq > 12:
        recommendations.append("Centralize hardcoded colors in :root custom properties to prevent palette sprawl.")
    return {
        "total_occurrences": extracted["total_occurrences"],
        "unique_color_count": uniq,
        "proposed_token_count": proposed["token_count"],
        "drift_cluster_count": clustered["drift_cluster_count"],
        "consolidation_ratio": savings_ratio,
        "root_css": proposed["root_css"],
        "contrast_notes": contrast_notes,
        "recommendations": recommendations,
    }


_HANDLERS = {
    "extract_css_colors": _extract_css_colors,
    "cluster_similar_colors": _cluster_similar_colors,
    "propose_color_tokens": _propose_color_tokens,
    "check_color_contrast": _check_color_contrast,
    "color_tokens_summary": _color_tokens_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline CSS color token consolidator.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
