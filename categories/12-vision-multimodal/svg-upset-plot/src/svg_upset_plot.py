"""Pure-stdlib UpSet multi-set intersection-matrix SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-upset-plot"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "bar": "#2563eb",
        "marginal": "#059669",
        "dot_on": "#0f172a",
        "dot_off": "#e2e8f0",
        "line": "#0f172a",
        "text": "#0f172a",
        "muted": "#64748b",
        "stripe": "#f8fafc",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "bar": "#60a5fa",
        "marginal": "#34d399",
        "dot_on": "#f1f5f9",
        "dot_off": "#334155",
        "line": "#e2e8f0",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "stripe": "#1e293b",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_upset_intersections",
        "description": "Compute exact exclusive bitmask intersections and marginal set sizes for 2-8 sets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sets": {"type": "object"},
                "sort_by": {"type": "string", "enum": ["size", "degree"]},
                "max_intersections": {"type": "integer"},
            },
            "required": ["sets"],
        },
    },
    {
        "name": "filter_upset_subsets",
        "description": "Filter exclusive intersections by min_size, min_degree, max_degree, or required set.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sets": {"type": "object"},
                "min_size": {"type": "integer"},
                "min_degree": {"type": "integer"},
                "max_degree": {"type": "integer"},
                "include_set": {"type": "string"},
            },
            "required": ["sets"],
        },
    },
    {
        "name": "summarize_set_exclusivity",
        "description": "Compute exclusive-only shares, overlap counts, and pairwise Jaccard similarity.",
        "inputSchema": {
            "type": "object",
            "properties": {"sets": {"type": "object"}},
            "required": ["sets"],
        },
    },
    {
        "name": "render_upset_svg",
        "description": "Render an accessible dark/light UpSet multi-set intersection-matrix SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sets": {"type": "object"},
                "sort_by": {"type": "string", "enum": ["size", "degree"]},
                "max_intersections": {"type": "integer"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["sets"],
        },
    },
    {
        "name": "export_upset_markdown",
        "description": "Export top exclusive intersections as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sets": {"type": "object"},
                "max_intersections": {"type": "integer"},
            },
            "required": ["sets"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _normalize_sets(sets: dict[str, Any]) -> tuple[list[str], list[set[str]]]:
    if not isinstance(sets, dict) or not (2 <= len(sets) <= 8):
        raise ValueError("sets must be an object containing between 2 and 8 named lists")
    names: list[str] = []
    objs: list[set[str]] = []
    for k, items in sets.items():
        nm = str(k).strip()
        if not nm:
            raise ValueError("set name cannot be empty")
        if not isinstance(items, list):
            raise ValueError(f"sets[{nm!r}] must be a list")
        names.append(nm)
        objs.append({str(x) for x in items})
    return names, objs


def compute_upset_intersections(
    sets: dict[str, Any],
    sort_by: str = "size",
    max_intersections: int = 16,
) -> dict[str, Any]:
    """Compute exact exclusive bitmask intersections for 2..8 sets."""
    if sort_by not in {"size", "degree"}:
        raise ValueError("sort_by must be 'size' or 'degree'")
    names, objs = _normalize_sets(sets)
    union: set[str] = set().union(*objs)
    if not union:
        raise ValueError("Union of sets must be non-empty")

    mask_counts: dict[int, int] = {}
    for elem in union:
        mask = 0
        for i, s_obj in enumerate(objs):
            if elem in s_obj:
                mask |= (1 << i)
        mask_counts[mask] = mask_counts.get(mask, 0) + 1

    records = []
    for mask, cnt in mask_counts.items():
        member_idx = [i for i in range(len(names)) if (mask & (1 << i))]
        member_names = [names[i] for i in member_idx]
        records.append({
            "mask": mask,
            "degree": len(member_idx),
            "members": member_names,
            "label": " ∩ ".join(member_names),
            "count": cnt,
            "share_pct": round((cnt / len(union)) * 100.0, 2),
        })

    if sort_by == "size":
        records.sort(key=lambda r: (-r["count"], r["degree"], r["label"]))
    else:
        records.sort(key=lambda r: (-r["degree"], -r["count"], r["label"]))

    cap = max(1, min(len(records), int(max_intersections)))
    marginals = [{"name": names[i], "size": len(objs[i])} for i in range(len(names))]
    return {
        "set_count": len(names),
        "total_union": len(union),
        "intersection_count": len(records),
        "sort_by": sort_by,
        "marginals": marginals,
        "intersections": records[:cap],
    }


def filter_upset_subsets(
    sets: dict[str, Any],
    min_size: int = 1,
    min_degree: int = 1,
    max_degree: int | None = None,
    include_set: str | None = None,
) -> dict[str, Any]:
    """Filter exclusive intersections by size, degree bounds, or included set."""
    data = compute_upset_intersections(sets, sort_by="size", max_intersections=256)
    hi_d = int(max_degree) if max_degree is not None else data["set_count"]
    inc = str(include_set).strip() if include_set else None
    matched = [
        r for r in data["intersections"]
        if r["count"] >= int(min_size)
        and int(min_degree) <= r["degree"] <= hi_d
        and (inc is None or inc in r["members"])
    ]
    return {"matched_count": len(matched), "total_matched_elements": sum(r["count"] for r in matched), "intersections": matched}


def summarize_set_exclusivity(sets: dict[str, Any]) -> dict[str, Any]:
    """Compute exclusive-only shares, overlaps, and pairwise Jaccard scores."""
    names, objs = _normalize_sets(sets)
    ex_list = []
    for i, nm in enumerate(names):
        others: set[str] = set().union(*(objs[j] for j in range(len(names)) if j != i))
        excl = len(objs[i] - others)
        sz = len(objs[i])
        ex_list.append({
            "name": nm,
            "size": sz,
            "exclusive": excl,
            "shared": sz - excl,
            "exclusivity_pct": round((excl / sz) * 100.0, 2) if sz else 0.0,
        })
    jaccard: dict[str, float] = {}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            u = len(objs[i] | objs[j])
            jaccard[f"{names[i]}|{names[j]}"] = round(len(objs[i] & objs[j]) / u, 4) if u else 0.0
    return {"sets": ex_list, "jaccard": jaccard}


def export_upset_markdown(sets: dict[str, Any], max_intersections: int = 12) -> dict[str, Any]:
    """Export top intersections as a Markdown table."""
    data = compute_upset_intersections(sets, sort_by="size", max_intersections=max_intersections)
    md = ["| Intersection | Degree | Count | Share |", "| --- | ---: | ---: | ---: |"]
    for r in data["intersections"]:
        md.append(f"| {r['label']} | {r['degree']} | {r['count']} | {r['share_pct']:.2f}% |")
    return {"total_union": data["total_union"], "markdown": "\n".join(md)}


def render_upset_svg(
    sets: dict[str, Any],
    sort_by: str = "size",
    max_intersections: int = 12,
    title: str = "UpSet Intersection Matrix",
    theme: str = "light",
    width: int = 760,
    height: int = 440,
) -> dict[str, Any]:
    """Render an accessible dark/light UpSet multi-set intersection-matrix SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    data = compute_upset_intersections(sets, sort_by=sort_by, max_intersections=max_intersections)
    ints = data["intersections"]
    margs = data["marginals"]
    n_sets = len(margs)
    n_ints = len(ints)

    w = max(520, int(width))
    h = max(340, int(height), 210 + n_sets * 28)
    top_pad = 64.0
    mat_row_h = 26.0
    mat_h = n_sets * mat_row_h
    mat_top = h - mat_h - 24.0
    bar_bottom = mat_top - 16.0
    bar_h = max(80.0, bar_bottom - top_pad)

    marg_w = 96.0
    lbl_w = 96.0
    mat_left = 20.0 + marg_w + lbl_w
    mat_w = max(120.0, w - mat_left - 24.0)
    col_w = mat_w / n_ints

    max_cnt = max(r["count"] for r in ints) or 1
    max_m = max(m["size"] for m in margs) or 1

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="up-title up-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="up-title">{_esc(title)}</title>',
        f'<desc id="up-desc">UpSet plot showing top {n_ints} exclusive intersections across {n_sets} sets (union {data["total_union"]}).</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{n_sets} sets | {n_ints}/{data["intersection_count"]} intersections | union: {data["total_union"]}</text>',
    ]

    # Alternating row stripes, marginal set bars, and set labels
    for si, mg in enumerate(margs):
        ry = mat_top + si * mat_row_h
        if si % 2 == 0:
            parts.append(f'<rect x="16" y="{ry:.1f}" width="{w - 32}" height="{mat_row_h:.1f}" fill="{th["stripe"]}" rx="2"/>')
        bw = (mg["size"] / max_m) * (marg_w - 8.0)
        parts.append(f'<rect x="{20.0 + marg_w - 4.0 - bw:.1f}" y="{ry + 6:.1f}" width="{bw:.1f}" height="{mat_row_h - 12:.1f}" rx="2" fill="{th["marginal"]}"><title>{_esc(mg["name"])}: {mg["size"]}</title></rect>')
        short = mg["name"] if len(mg["name"]) <= 12 else mg["name"][:11] + "…"
        parts.append(f'<text x="{20.0 + marg_w + 8.0:.1f}" y="{ry + mat_row_h * 0.5 + 3.5:.1f}" fill="{th["text"]}" font-size="10.5" font-weight="600">{_esc(short)}</text>')

    # Top intersection bars & binary membership dot-matrix
    set_idx_map = {mg["name"]: i for i, mg in enumerate(margs)}
    for ci, inter in enumerate(ints):
        cx = mat_left + (ci + 0.5) * col_w
        bw = max(8.0, min(28.0, col_w * 0.62))
        bh = (inter["count"] / max_cnt) * (bar_h - 18.0)
        by = bar_bottom - bh
        tip = f"{inter['label']}: {inter['count']} ({inter['share_pct']:.1f}%)"
        parts.append(f'<rect x="{cx - bw * 0.5:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="2" fill="{th["bar"]}"><title>{_esc(tip)}</title></rect>')
        parts.append(f'<text x="{cx:.1f}" y="{by - 4:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="9" font-weight="600">{inter["count"]}</text>')

        active_rows = sorted(set_idx_map[nm] for nm in inter["members"])
        if len(active_rows) >= 2:
            y_lo = mat_top + (active_rows[0] + 0.5) * mat_row_h
            y_hi = mat_top + (active_rows[-1] + 0.5) * mat_row_h
            parts.append(f'<line x1="{cx:.1f}" y1="{y_lo:.1f}" x2="{cx:.1f}" y2="{y_hi:.1f}" stroke="{th["line"]}" stroke-width="2.2"/>')
        for si in range(n_sets):
            cy = mat_top + (si + 0.5) * mat_row_h
            on = si in active_rows
            col = th["dot_on"] if on else th["dot_off"]
            r = 5.2 if on else 4.2
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{col}"/>')

    parts.append(f'<text x="{20.0 + marg_w - 4.0:.1f}" y="{mat_top - 6:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9">Set Size</text>')
    parts.append("</svg>")
    return {
        "set_count": n_sets,
        "intersection_count": n_ints,
        "total_union": data["total_union"],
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
        if name == "compute_upset_intersections":
            res = compute_upset_intersections(
                payload["sets"], sort_by=str(payload.get("sort_by", "size")),
                max_intersections=int(payload.get("max_intersections", 16)),
            )
        elif name == "filter_upset_subsets":
            res = filter_upset_subsets(
                payload["sets"],
                min_size=int(payload.get("min_size", 1)),
                min_degree=int(payload.get("min_degree", 1)),
                max_degree=payload.get("max_degree"),
                include_set=payload.get("include_set"),
            )
        elif name == "summarize_set_exclusivity":
            res = summarize_set_exclusivity(payload["sets"])
        elif name == "render_upset_svg":
            res = render_upset_svg(
                payload["sets"],
                sort_by=str(payload.get("sort_by", "size")),
                max_intersections=int(payload.get("max_intersections", 12)),
                title=str(payload.get("title", "UpSet Intersection Matrix")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 760)), height=int(payload.get("height", 440)),
            )
        elif name == "export_upset_markdown":
            res = export_upset_markdown(payload["sets"], max_intersections=int(payload.get("max_intersections", 12)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="UpSet intersection-matrix SVG generator")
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
