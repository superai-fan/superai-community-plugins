"""Pure-stdlib proportional 2-set and 3-set Venn/Euler diagram SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-euler-venn"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "label_bg": "rgba(255,255,255,0.72)",
        "colors": ["#2563eb", "#059669", "#d97706"],
        "stroke": "#ffffff",
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "label_bg": "rgba(15,23,42,0.72)",
        "colors": ["#60a5fa", "#34d399", "#fbbf24"],
        "stroke": "#0f172a",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_set_regions",
        "description": "Compute disjoint region counts, percentages, totals, and Jaccard similarity from sets or explicit regions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sets": {"type": "object"},
                "regions": {"type": "object"},
                "labels": {"type": "array"},
            },
        },
    },
    {
        "name": "solve_two_set_geometry",
        "description": "Solve area-proportional circle radii and separation distance for a 2-set Euler diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "size_a": {"type": "number"},
                "size_b": {"type": "number"},
                "overlap": {"type": "number"},
                "max_width": {"type": "number"},
                "max_height": {"type": "number"},
            },
            "required": ["size_a", "size_b", "overlap"],
        },
    },
    {
        "name": "analyze_set_overlaps",
        "description": "Compute exclusivity ratios, subset/disjoint flags, and dominant overlap pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sets": {"type": "object"},
                "regions": {"type": "object"},
                "labels": {"type": "array"},
            },
        },
    },
    {
        "name": "render_venn_svg",
        "description": "Render an accessible dark/light proportional 2-set or 3-set Venn/Euler diagram SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sets": {"type": "object"},
                "regions": {"type": "object"},
                "labels": {"type": "array"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "show_pct": {"type": "boolean"},
            },
        },
    },
    {
        "name": "export_region_table",
        "description": "Export disjoint region breakdown rows and a Markdown summary table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sets": {"type": "object"},
                "regions": {"type": "object"},
                "labels": {"type": "array"},
            },
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _lens_area(r1: float, r2: float, d: float) -> float:
    """Exact overlap area of two circles with radii r1, r2 at center distance d."""
    if d >= r1 + r2:
        return 0.0
    if d <= abs(r1 - r2):
        return math.pi * (min(r1, r2) ** 2)
    c1 = max(-1.0, min(1.0, (d * d + r1 * r1 - r2 * r2) / (2.0 * d * r1)))
    c2 = max(-1.0, min(1.0, (d * d + r2 * r2 - r1 * r1) / (2.0 * d * r2)))
    term = max(0.0, (-d + r1 + r2) * (d + r1 - r2) * (d - r1 + r2) * (d + r1 + r2))
    return r1 * r1 * math.acos(c1) + r2 * r2 * math.acos(c2) - 0.5 * math.sqrt(term)


def compute_set_regions(
    sets: dict[str, list[Any]] | None = None,
    regions: dict[str, Any] | None = None,
    labels: list[str] | None = None,
) -> dict[str, Any]:
    """Compute disjoint region counts, set sizes, percentages, and Jaccard similarity."""
    if sets is not None:
        if not isinstance(sets, dict) or len(sets) not in {2, 3}:
            raise ValueError("sets must contain 2 or 3 named member lists")
        names = [str(k).strip() for k in sets.keys()]
        if any(not n for n in names):
            raise ValueError("set names cannot be empty")
        s_objs = [set(map(str, sets[k])) for k in sets.keys()]
        if len(s_objs) == 2:
            sa, sb = s_objs
            reg = {
                "only_a": len(sa - sb),
                "only_b": len(sb - sa),
                "ab": len(sa & sb),
            }
        else:
            sa, sb, sc = s_objs
            reg = {
                "only_a": len(sa - sb - sc),
                "only_b": len(sb - sa - sc),
                "only_c": len(sc - sa - sb),
                "ab": len((sa & sb) - sc),
                "ac": len((sa & sc) - sb),
                "bc": len((sb & sc) - sa),
                "abc": len(sa & sb & sc),
            }
    elif regions is not None:
        if not isinstance(regions, dict):
            raise ValueError("regions must be an object")
        is_three = any(k in regions for k in ("only_c", "ac", "bc", "abc"))
        count = 3 if is_three else 2
        default_labels = ["Set Alpha", "Set Beta", "Set Gamma"][:count]
        if labels is not None:
            if not isinstance(labels, list) or len(labels) != count:
                raise ValueError(f"labels must have length {count}")
            names = [str(x).strip() or default_labels[i] for i, x in enumerate(labels)]
        else:
            names = default_labels
        keys = ("only_a", "only_b", "only_c", "ab", "ac", "bc", "abc") if is_three else ("only_a", "only_b", "ab")
        reg = {}
        for k in keys:
            val = int(regions.get(k, 0))
            if val < 0:
                raise ValueError(f"regions[{k!r}] must be non-negative")
            reg[k] = val
    else:
        raise ValueError("Provide either 'sets' or 'regions'")

    total = sum(reg.values())
    if len(names) == 2:
        size_a = reg["only_a"] + reg["ab"]
        size_b = reg["only_b"] + reg["ab"]
        sizes = {names[0]: size_a, names[1]: size_b}
        union_ab = size_a + size_b - reg["ab"]
        jaccard = {f"{names[0]}|{names[1]}": round(reg["ab"] / union_ab, 4) if union_ab else 0.0}
    else:
        size_a = reg["only_a"] + reg["ab"] + reg["ac"] + reg["abc"]
        size_b = reg["only_b"] + reg["ab"] + reg["bc"] + reg["abc"]
        size_c = reg["only_c"] + reg["ac"] + reg["bc"] + reg["abc"]
        sizes = {names[0]: size_a, names[1]: size_b, names[2]: size_c}
        i_ab = reg["ab"] + reg["abc"]
        i_ac = reg["ac"] + reg["abc"]
        i_bc = reg["bc"] + reg["abc"]
        jaccard = {
            f"{names[0]}|{names[1]}": round(i_ab / (size_a + size_b - i_ab), 4) if (size_a + size_b - i_ab) else 0.0,
            f"{names[0]}|{names[2]}": round(i_ac / (size_a + size_c - i_ac), 4) if (size_a + size_c - i_ac) else 0.0,
            f"{names[1]}|{names[2]}": round(i_bc / (size_b + size_c - i_bc), 4) if (size_b + size_c - i_bc) else 0.0,
        }

    pcts = {k: round((v / total) * 100.0, 2) if total else 0.0 for k, v in reg.items()}
    return {
        "set_count": len(names),
        "labels": names,
        "total_union": total,
        "set_sizes": sizes,
        "regions": reg,
        "percentages": pcts,
        "jaccard": jaccard,
    }


def solve_two_set_geometry(
    size_a: float,
    size_b: float,
    overlap: float,
    max_width: float = 520.0,
    max_height: float = 280.0,
) -> dict[str, Any]:
    """Solve area-proportional circle radii and separation distance for 2-set Euler diagram."""
    sa, sb, ov = float(size_a), float(size_b), float(overlap)
    if sa < 0 or sb < 0 or ov < 0:
        raise ValueError("sizes and overlap must be non-negative")
    if ov > min(sa, sb):
        raise ValueError("overlap cannot exceed min(size_a, size_b)")
    if sa == 0 and sb == 0:
        return {"r_a": 0.0, "r_b": 0.0, "distance": 0.0, "area_error": 0.0, "relationship": "empty"}

    r_a = math.sqrt(sa / math.pi) if sa > 0 else 0.0
    r_b = math.sqrt(sb / math.pi) if sb > 0 else 0.0
    if ov == 0:
        dist = r_a + r_b + max(r_a, r_b) * 0.25
        rel = "disjoint"
    elif ov == min(sa, sb):
        dist = abs(r_a - r_b) * 0.5
        rel = "subset"
    else:
        lo, hi = abs(r_a - r_b), r_a + r_b
        for _ in range(48):
            mid = (lo + hi) * 0.5
            if _lens_area(r_a, r_b, mid) > ov:
                lo = mid
            else:
                hi = mid
        dist = (lo + hi) * 0.5
        rel = "overlap"

    raw_w = r_a + dist + r_b
    raw_h = 2.0 * max(r_a, r_b)
    scale = min(max_width / max(1e-6, raw_w), max_height / max(1e-6, raw_h))
    achieved = _lens_area(r_a, r_b, dist)
    return {
        "r_a": round(r_a * scale, 2),
        "r_b": round(r_b * scale, 2),
        "distance": round(dist * scale, 2),
        "scale": round(scale, 4),
        "area_error": round(abs(achieved - ov), 4),
        "relationship": rel,
    }


def analyze_set_overlaps(
    sets: dict[str, list[Any]] | None = None,
    regions: dict[str, Any] | None = None,
    labels: list[str] | None = None,
) -> dict[str, Any]:
    """Summarize exclusivity ratios, subset/disjoint flags, and dominant overlap pair."""
    data = compute_set_regions(sets=sets, regions=regions, labels=labels)
    names = data["labels"]
    reg = data["regions"]
    sizes = data["set_sizes"]
    only_keys = ["only_a", "only_b"] + (["only_c"] if len(names) == 3 else [])
    exclusivity = {
        names[i]: round(reg[only_keys[i]] / sizes[names[i]], 4) if sizes[names[i]] else 0.0
        for i in range(len(names))
    }
    dominant_pair = max(data["jaccard"].items(), key=lambda kv: kv[1])[0]
    flags: list[str] = []
    if all(v == 0.0 for v in data["jaccard"].values()):
        flags.append("disjoint")
    if len(names) == 2:
        if reg["only_a"] == 0 and reg["ab"] > 0:
            flags.append(f"{names[0]}_subset_of_{names[1]}")
        if reg["only_b"] == 0 and reg["ab"] > 0:
            flags.append(f"{names[1]}_subset_of_{names[0]}")
    else:
        if reg["abc"] > 0:
            flags.append("has_triple_overlap")
    return {
        "set_count": data["set_count"],
        "total_union": data["total_union"],
        "exclusivity": exclusivity,
        "jaccard": data["jaccard"],
        "dominant_pair": dominant_pair,
        "flags": flags,
    }


def _region_label(key: str, names: list[str]) -> str:
    if key == "only_a":
        return f"{names[0]} only"
    if key == "only_b":
        return f"{names[1]} only"
    if key == "only_c":
        return f"{names[2]} only"
    if key == "ab":
        return f"{names[0]} ∩ {names[1]}" if len(names) == 2 else f"({names[0]} ∩ {names[1]}) only"
    if key == "ac":
        return f"({names[0]} ∩ {names[2]}) only"
    if key == "bc":
        return f"({names[1]} ∩ {names[2]}) only"
    return f"{names[0]} ∩ {names[1]} ∩ {names[2]}"


def export_region_table(
    sets: dict[str, list[Any]] | None = None,
    regions: dict[str, Any] | None = None,
    labels: list[str] | None = None,
) -> dict[str, Any]:
    """Export disjoint region breakdown list and Markdown table."""
    data = compute_set_regions(sets=sets, regions=regions, labels=labels)
    names = data["labels"]
    rows = [
        {"key": k, "label": _region_label(k, names), "count": v, "pct": data["percentages"][k]}
        for k, v in data["regions"].items()
    ]
    md = ["| Region | Count | Share |", "| --- | ---: | ---: |"]
    for row in rows:
        md.append(f"| {row['label']} | {row['count']} | {row['pct']:.2f}% |")
    return {"total_union": data["total_union"], "rows": rows, "markdown": "\n".join(md)}


def render_venn_svg(
    sets: dict[str, list[Any]] | None = None,
    regions: dict[str, Any] | None = None,
    labels: list[str] | None = None,
    title: str = "Euler / Venn Overlap",
    theme: str = "light",
    width: int = 640,
    height: int = 420,
    show_pct: bool = True,
) -> dict[str, Any]:
    """Render an accessible dark/light proportional 2-set or 3-set Venn/Euler SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    data = compute_set_regions(sets=sets, regions=regions, labels=labels)
    names = data["labels"]
    reg = data["regions"]
    pcts = data["percentages"]
    w, h = max(360, int(width)), max(300, int(height))

    def lbl_txt(k: str) -> str:
        return f"{reg[k]} ({pcts[k]:.0f}%)" if show_pct else str(reg[k])

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="vn-title vn-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="vn-title">{_esc(title)}</title>',
        f'<desc id="vn-desc">{data["set_count"]}-set overlap diagram with union total {data["total_union"]}.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">total union: {data["total_union"]} | {data["set_count"]} sets</text>',
    ]

    cx, cy = w * 0.5, h * 0.53
    if data["set_count"] == 2:
        sa = data["set_sizes"][names[0]]
        sb = data["set_sizes"][names[1]]
        geom = solve_two_set_geometry(sa, sb, reg["ab"], max_width=w - 110, max_height=h - 140)
        ra, rb, dist = max(18.0, geom["r_a"]), max(18.0, geom["r_b"]), geom["distance"]
        span = ra + dist + rb
        ax = cx - span * 0.5 + ra
        bx = ax + dist
        parts.append(f'<circle cx="{ax:.1f}" cy="{cy:.1f}" r="{ra:.1f}" fill="{th["colors"][0]}" fill-opacity="0.42" stroke="{th["colors"][0]}" stroke-width="2"><title>{_esc(names[0])}: {sa}</title></circle>')
        parts.append(f'<circle cx="{bx:.1f}" cy="{cy:.1f}" r="{rb:.1f}" fill="{th["colors"][1]}" fill-opacity="0.42" stroke="{th["colors"][1]}" stroke-width="2"><title>{_esc(names[1])}: {sb}</title></circle>')
        # Set title labels above each circle
        parts.append(f'<text x="{ax:.1f}" y="{cy - ra - 10:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="12" font-weight="600">{_esc(names[0])} ({sa})</text>')
        parts.append(f'<text x="{bx:.1f}" y="{cy - rb - 10:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="12" font-weight="600">{_esc(names[1])} ({sb})</text>')
        # Region count annotations
        left_x = ax - min(ra * 0.42, max(0.0, dist * 0.42))
        right_x = bx + min(rb * 0.42, max(0.0, dist * 0.42))
        mid_x = (max(ax - ra, bx - rb) + min(ax + ra, bx + rb)) * 0.5 if dist < ra + rb else (ax + bx) * 0.5
        parts.append(f'<text x="{left_x:.1f}" y="{cy + 4:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="11.5" font-weight="600">{_esc(lbl_txt("only_a"))}</text>')
        parts.append(f'<text x="{right_x:.1f}" y="{cy + 4:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="11.5" font-weight="600">{_esc(lbl_txt("only_b"))}</text>')
        if reg["ab"] > 0 or dist < ra + rb:
            parts.append(f'<text x="{mid_x:.1f}" y="{cy + 4:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="11.5" font-weight="700">{_esc(lbl_txt("ab"))}</text>')
    else:
        r = min(w, h) * 0.255
        off = r * 0.62
        centers = [
            (cx - off, cy - off * 0.42),
            (cx + off, cy - off * 0.42),
            (cx, cy + off * 0.85),
        ]
        for i, (px, py) in enumerate(centers):
            sz = data["set_sizes"][names[i]]
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r:.1f}" fill="{th["colors"][i]}" fill-opacity="0.34" stroke="{th["colors"][i]}" stroke-width="2"><title>{_esc(names[i])}: {sz}</title></circle>')
        parts.append(f'<text x="{centers[0][0] - r * 0.35:.1f}" y="{centers[0][1] - r - 8:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="11.5" font-weight="600">{_esc(names[0])} ({data["set_sizes"][names[0]]})</text>')
        parts.append(f'<text x="{centers[1][0] + r * 0.35:.1f}" y="{centers[1][1] - r - 8:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="11.5" font-weight="600">{_esc(names[1])} ({data["set_sizes"][names[1]]})</text>')
        parts.append(f'<text x="{centers[2][0]:.1f}" y="{centers[2][1] + r + 16:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="11.5" font-weight="600">{_esc(names[2])} ({data["set_sizes"][names[2]]})</text>')
        label_pos = {
            "only_a": (centers[0][0] - r * 0.42, centers[0][1] - r * 0.14),
            "only_b": (centers[1][0] + r * 0.42, centers[1][1] - r * 0.14),
            "only_c": (centers[2][0], centers[2][1] + r * 0.5),
            "ab": (cx, centers[0][1] - r * 0.2),
            "ac": (cx - off * 0.72, cy + off * 0.36),
            "bc": (cx + off * 0.72, cy + off * 0.36),
            "abc": (cx, cy + 4.0),
        }
        for key, (lx, ly) in label_pos.items():
            fw = "700" if key == "abc" else "600"
            parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="10.5" font-weight="{fw}">{_esc(reg[key])}</text>')

    parts.append("</svg>")
    return {
        "set_count": data["set_count"],
        "total_union": data["total_union"],
        "regions": reg,
        "width": w,
        "height": h,
        "theme": t_key,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_set_regions":
            res = compute_set_regions(
                sets=payload.get("sets"), regions=payload.get("regions"), labels=payload.get("labels"),
            )
        elif name == "solve_two_set_geometry":
            res = solve_two_set_geometry(
                payload["size_a"], payload["size_b"], payload["overlap"],
                max_width=float(payload.get("max_width", 520.0)),
                max_height=float(payload.get("max_height", 280.0)),
            )
        elif name == "analyze_set_overlaps":
            res = analyze_set_overlaps(
                sets=payload.get("sets"), regions=payload.get("regions"), labels=payload.get("labels"),
            )
        elif name == "render_venn_svg":
            res = render_venn_svg(
                sets=payload.get("sets"), regions=payload.get("regions"), labels=payload.get("labels"),
                title=str(payload.get("title", "Euler / Venn Overlap")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 640)), height=int(payload.get("height", 420)),
                show_pct=bool(payload.get("show_pct", True)),
            )
        elif name == "export_region_table":
            res = export_region_table(
                sets=payload.get("sets"), regions=payload.get("regions"), labels=payload.get("labels"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Proportional Euler/Venn SVG generator")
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
