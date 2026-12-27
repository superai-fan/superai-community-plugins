"""Pure-stdlib accessible 80/20 Pareto bar + cumulative-% curve SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-chart-pareto-svg"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "axis": "#475569",
        "bar_vital": "#2563eb",
        "bar_other": "#94a3b8",
        "curve": "#dc2626",
        "threshold": "#d97706",
        "text": "#0f172a",
        "muted": "#64748b",
        "dot_stroke": "#ffffff",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "axis": "#94a3b8",
        "bar_vital": "#60a5fa",
        "bar_other": "#475569",
        "curve": "#fb7185",
        "threshold": "#fbbf24",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "dot_stroke": "#0f172a",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_pareto_table",
        "description": "Sort category values descending and compute share %, cumulative %, and vital-few flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": ["object", "array"]},
                "threshold_pct": {"type": "number"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "find_vital_few",
        "description": "Identify the minimal vital-few categories reaching threshold_pct and concentration metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": ["object", "array"]},
                "threshold_pct": {"type": "number"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "compare_pareto_snapshots",
        "description": "Compare baseline vs current Pareto counts with deltas and rank shifts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": ["object", "array"]},
                "current": {"type": ["object", "array"]},
                "threshold_pct": {"type": "number"},
            },
            "required": ["baseline", "current"],
        },
    },
    {
        "name": "render_pareto_svg",
        "description": "Render an accessible dark/light dual-axis Pareto SVG with cumulative curve and threshold line.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": ["object", "array"]},
                "threshold_pct": {"type": "number"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "export_pareto_markdown",
        "description": "Export Pareto ranking table as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": ["object", "array"]},
                "threshold_pct": {"type": "number"},
            },
            "required": ["items"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.0f}"
    if abs(val) >= 10:
        return f"{val:.1f}"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _normalize_items(items: Any) -> list[tuple[str, float]]:
    pairs: list[tuple[str, float]] = []
    if isinstance(items, dict):
        for k, v in items.items():
            label = str(k).strip()
            val = float(v)
            if not label:
                raise ValueError("Item label cannot be empty")
            if not math.isfinite(val) or val < 0:
                raise ValueError(f"Item {label!r} must be a non-negative finite number")
            pairs.append((label, val))
    elif isinstance(items, list):
        for idx, raw in enumerate(items):
            if isinstance(raw, dict) and "label" in raw and "value" in raw:
                label, val = str(raw["label"]).strip(), float(raw["value"])
            elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
                label, val = str(raw[0]).strip(), float(raw[1])
            else:
                raise ValueError(f"items[{idx}] must be [label, value] or object with label/value")
            if not label or not math.isfinite(val) or val < 0:
                raise ValueError(f"items[{idx}] has invalid label or negative value")
            pairs.append((label, val))
    else:
        raise ValueError("items must be an object or array of [label, value] pairs")
    if not pairs:
        raise ValueError("items must not be empty")
    return pairs


def compute_pareto_table(items: Any, threshold_pct: float = 80.0) -> dict[str, Any]:
    """Sort categories descending and compute shares, cumulative %, and vital-few flags."""
    pairs = _normalize_items(items)
    thresh = float(threshold_pct)
    if not (0.0 < thresh <= 100.0):
        raise ValueError("threshold_pct must be in (0, 100]")
    pairs.sort(key=lambda kv: (-kv[1], kv[0]))
    total = sum(v for _, v in pairs)
    if total <= 0:
        raise ValueError("Sum of item values must be greater than zero")

    rows: list[dict[str, Any]] = []
    cum = 0.0
    crossed = False
    for rank, (label, val) in enumerate(pairs, start=1):
        share = (val / total) * 100.0
        prev_cum = cum
        cum = min(100.0, cum + share)
        # Include the category that crosses the threshold inside vital_few
        is_vital = not crossed
        if cum >= thresh - 1e-9 or prev_cum >= thresh - 1e-9:
            crossed = True
        rows.append({
            "rank": rank,
            "label": label,
            "value": round(val, 4),
            "share_pct": round(share, 2),
            "cumulative_pct": round(cum, 2),
            "vital_few": is_vital,
        })

    vital_count = sum(1 for r in rows if r["vital_few"])
    return {
        "total": round(total, 4),
        "category_count": len(rows),
        "threshold_pct": thresh,
        "vital_count": vital_count,
        "rows": rows,
    }


def find_vital_few(items: Any, threshold_pct: float = 80.0) -> dict[str, Any]:
    """Return minimal vital-few categories, trivial-many count, and concentration index."""
    table = compute_pareto_table(items, threshold_pct=threshold_pct)
    vital = [r for r in table["rows"] if r["vital_few"]]
    n = table["category_count"]
    top_share = vital[-1]["cumulative_pct"] if vital else 0.0
    vital_ratio = len(vital) / n
    conformity = round(max(0.0, min(1.0, (top_share / 100.0) - vital_ratio + 0.4)), 4)
    return {
        "threshold_pct": table["threshold_pct"],
        "vital_count": len(vital),
        "trivial_count": n - len(vital),
        "vital_category_pct": round(vital_ratio * 100.0, 2),
        "vital_value_pct": round(top_share, 2),
        "concentration_conformity": conformity,
        "vital_labels": [r["label"] for r in vital],
    }


def compare_pareto_snapshots(
    baseline: Any,
    current: Any,
    threshold_pct: float = 80.0,
) -> dict[str, Any]:
    """Compare baseline vs current Pareto snapshots with deltas and rank shifts."""
    base_t = compute_pareto_table(baseline, threshold_pct=threshold_pct)
    curr_t = compute_pareto_table(current, threshold_pct=threshold_pct)
    base_map = {r["label"]: r for r in base_t["rows"]}
    curr_map = {r["label"]: r for r in curr_t["rows"]}
    labels = sorted(set(base_map.keys()) | set(curr_map.keys()))

    diffs: list[dict[str, Any]] = []
    for lbl in labels:
        bv = base_map[lbl]["value"] if lbl in base_map else 0.0
        cv = curr_map[lbl]["value"] if lbl in curr_map else 0.0
        br = base_map[lbl]["rank"] if lbl in base_map else None
        cr = curr_map[lbl]["rank"] if lbl in curr_map else None
        delta = cv - bv
        diffs.append({
            "label": lbl,
            "baseline_value": bv,
            "current_value": cv,
            "delta": round(delta, 4),
            "baseline_rank": br,
            "current_rank": cr,
            "rank_shift": (br - cr) if (br is not None and cr is not None) else None,
        })
    diffs.sort(key=lambda d: d["delta"])
    return {
        "baseline_total": base_t["total"],
        "current_total": curr_t["total"],
        "total_delta": round(curr_t["total"] - base_t["total"], 4),
        "baseline_vital_count": base_t["vital_count"],
        "current_vital_count": curr_t["vital_count"],
        "changes": diffs,
    }


def export_pareto_markdown(items: Any, threshold_pct: float = 80.0) -> dict[str, Any]:
    """Export Pareto table as Markdown."""
    table = compute_pareto_table(items, threshold_pct=threshold_pct)
    lines = ["| Rank | Category | Value | Share | Cumulative | Vital |", "| ---: | --- | ---: | ---: | ---: | --- |"]
    for r in table["rows"]:
        flag = "yes" if r["vital_few"] else "no"
        lines.append(f"| {r['rank']} | {r['label']} | {_fmt_num(r['value'])} | {r['share_pct']:.2f}% | {r['cumulative_pct']:.2f}% | {flag} |")
    return {"total": table["total"], "vital_count": table["vital_count"], "markdown": "\n".join(lines)}


def render_pareto_svg(
    items: Any,
    threshold_pct: float = 80.0,
    title: str = "Pareto 80/20 Chart",
    theme: str = "light",
    width: int = 720,
    height: int = 420,
) -> dict[str, Any]:
    """Render an accessible dark/light dual-axis Pareto SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    table = compute_pareto_table(items, threshold_pct=threshold_pct)
    rows = table["rows"]
    n = len(rows)
    w, h = max(420, int(width)), max(280, int(height))
    left, right, top, bottom = 58.0, 56.0, 62.0, 74.0
    plot_w = w - left - right
    plot_h = h - top - bottom
    max_val = max(r["value"] for r in rows) or 1.0
    slot_w = plot_w / n
    bar_w = max(8.0, slot_w * 0.66)

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="pr-title pr-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="pr-title">{_esc(title)}</title>',
        f'<desc id="pr-desc">Pareto chart across {n} categories totaling {table["total"]}; {table["vital_count"]} vital few cover {table["threshold_pct"]}%.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">total: {_fmt_num(table["total"])} | vital few: {table["vital_count"]}/{n} (threshold {table["threshold_pct"]:.0f}%)</text>',
    ]

    # Gridlines & dual axis labels (left = value, right = cumulative %)
    for tick_i in range(5):
        frac = tick_i / 4.0
        gy = top + (1.0 - frac) * plot_h
        parts.append(f'<line x1="{left:.1f}" y1="{gy:.1f}" x2="{left + plot_w:.1f}" y2="{gy:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        parts.append(f'<text x="{left - 8:.1f}" y="{gy + 3.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9.5">{_fmt_num(max_val * frac)}</text>')
        parts.append(f'<text x="{left + plot_w + 8:.1f}" y="{gy + 3.5:.1f}" text-anchor="start" fill="{th["muted"]}" font-size="9.5">{int(round(frac * 100))}%</text>')

    # Threshold dashed reference line
    ty = top + (1.0 - table["threshold_pct"] / 100.0) * plot_h
    parts.append(f'<line x1="{left:.1f}" y1="{ty:.1f}" x2="{left + plot_w:.1f}" y2="{ty:.1f}" stroke="{th["threshold"]}" stroke-width="1.4" stroke-dasharray="5 4"/>')
    parts.append(f'<text x="{left + plot_w - 4:.1f}" y="{ty - 5:.1f}" text-anchor="end" fill="{th["threshold"]}" font-size="9.5" font-weight="600">{table["threshold_pct"]:.0f}%</text>')

    # Bars & cumulative points
    curve_pts: list[tuple[float, float, dict[str, Any]]] = []
    for i, r in enumerate(rows):
        cx = left + (i + 0.5) * slot_w
        bh = (r["value"] / max_val) * plot_h
        by = top + plot_h - bh
        col = th["bar_vital"] if r["vital_few"] else th["bar_other"]
        tip = f"{r['label']}: {_fmt_num(r['value'])} ({r['share_pct']:.1f}%, cum {r['cumulative_pct']:.1f}%)"
        parts.append(f'<rect x="{cx - bar_w * 0.5:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="2" fill="{col}"><title>{_esc(tip)}</title></rect>')
        lbl = r["label"] if len(r["label"]) <= 12 else r["label"][:11] + "…"
        parts.append(f'<text x="{cx:.1f}" y="{top + plot_h + 16:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="9.5">{_esc(lbl)}</text>')
        cy = top + (1.0 - r["cumulative_pct"] / 100.0) * plot_h
        curve_pts.append((cx, cy, r))

    pts_str = " ".join(f"{cx:.1f},{cy:.1f}" for cx, cy, _ in curve_pts)
    parts.append(f'<polyline points="{pts_str}" fill="none" stroke="{th["curve"]}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>')
    for cx, cy, r in curve_pts:
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.6" fill="{th["curve"]}" stroke="{th["dot_stroke"]}" stroke-width="1.2"><title>{_esc(r["label"])} cum: {r["cumulative_pct"]:.1f}%</title></circle>')

    # Axes & legend
    parts.append(f'<line x1="{left:.1f}" y1="{top:.1f}" x2="{left:.1f}" y2="{top + plot_h:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')
    parts.append(f'<line x1="{left:.1f}" y1="{top + plot_h:.1f}" x2="{left + plot_w:.1f}" y2="{top + plot_h:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')
    ly = h - 18.0
    parts.append(f'<rect x="24" y="{ly - 9:.1f}" width="10" height="10" rx="2" fill="{th["bar_vital"]}"/>')
    parts.append(f'<text x="39" y="{ly:.1f}" fill="{th["text"]}" font-size="10">Vital few</text>')
    parts.append(f'<rect x="108" y="{ly - 9:.1f}" width="10" height="10" rx="2" fill="{th["bar_other"]}"/>')
    parts.append(f'<text x="123" y="{ly:.1f}" fill="{th["text"]}" font-size="10">Trivial many</text>')
    parts.append(f'<line x1="210" y1="{ly - 4:.1f}" x2="226" y2="{ly - 4:.1f}" stroke="{th["curve"]}" stroke-width="2.2"/>')
    parts.append(f'<text x="232" y="{ly:.1f}" fill="{th["text"]}" font-size="10">Cumulative %</text>')
    parts.append("</svg>")
    return {
        "category_count": n,
        "vital_count": table["vital_count"],
        "total": table["total"],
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
        if name == "compute_pareto_table":
            res = compute_pareto_table(payload["items"], threshold_pct=float(payload.get("threshold_pct", 80.0)))
        elif name == "find_vital_few":
            res = find_vital_few(payload["items"], threshold_pct=float(payload.get("threshold_pct", 80.0)))
        elif name == "compare_pareto_snapshots":
            res = compare_pareto_snapshots(
                payload["baseline"], payload["current"], threshold_pct=float(payload.get("threshold_pct", 80.0))
            )
        elif name == "render_pareto_svg":
            res = render_pareto_svg(
                payload["items"],
                threshold_pct=float(payload.get("threshold_pct", 80.0)),
                title=str(payload.get("title", "Pareto 80/20 Chart")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 720)), height=int(payload.get("height", 420)),
            )
        elif name == "export_pareto_markdown":
            res = export_pareto_markdown(payload["items"], threshold_pct=float(payload.get("threshold_pct", 80.0)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Pareto 80/20 chart SVG generator")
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
