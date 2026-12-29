"""Pure-stdlib population/cohort pyramid and diverging mirror-bar SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-pyramid-chart"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "left": "#2563eb",
        "right": "#059669",
        "delta": "#d97706",
        "text": "#0f172a",
        "muted": "#64748b",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "left": "#60a5fa",
        "right": "#34d399",
        "delta": "#fbbf24",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_pyramid_stats",
        "description": "Compute left/right totals, shares, per-band balance deltas, and symmetry index.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bands": {"type": "array"},
                "left_label": {"type": "string"},
                "right_label": {"type": "string"},
            },
            "required": ["bands"],
        },
    },
    {
        "name": "detect_cohort_skew",
        "description": "Flag cohort bands exceeding skew_threshold and report leaning side.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bands": {"type": "array"},
                "skew_threshold": {"type": "number"},
                "left_label": {"type": "string"},
                "right_label": {"type": "string"},
            },
            "required": ["bands"],
        },
    },
    {
        "name": "normalize_pyramid_mode",
        "description": "Return band values formatted in count, total_pct, or side_pct mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bands": {"type": "array"},
                "mode": {"type": "string", "enum": ["count", "total_pct", "side_pct"]},
            },
            "required": ["bands"],
        },
    },
    {
        "name": "render_pyramid_svg",
        "description": "Render an accessible dark/light diverging mirror-bar pyramid SVG with centered axis labels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bands": {"type": "array"},
                "left_label": {"type": "string"},
                "right_label": {"type": "string"},
                "mode": {"type": "string", "enum": ["count", "total_pct", "side_pct"]},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["bands"],
        },
    },
    {
        "name": "export_pyramid_table",
        "description": "Export structured comparison rows and a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bands": {"type": "array"},
                "left_label": {"type": "string"},
                "right_label": {"type": "string"},
            },
            "required": ["bands"],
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


def _normalize_bands(bands: list[Any]) -> list[dict[str, Any]]:
    if not isinstance(bands, list) or not bands:
        raise ValueError("bands must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(bands):
        if isinstance(raw, dict) and "label" in raw and "left" in raw and "right" in raw:
            lbl, lv, rv = str(raw["label"]).strip(), float(raw["left"]), float(raw["right"])
        elif isinstance(raw, (list, tuple)) and len(raw) >= 3:
            lbl, lv, rv = str(raw[0]).strip(), float(raw[1]), float(raw[2])
        else:
            raise ValueError(f"bands[{idx}] must be [label, left, right] or object with label/left/right")
        if not lbl:
            raise ValueError(f"bands[{idx}] label cannot be empty")
        if not (math.isfinite(lv) and math.isfinite(rv)) or lv < 0 or rv < 0:
            raise ValueError(f"bands[{idx}] values must be non-negative finite numbers")
        out.append({"label": lbl, "left": lv, "right": rv})
    return out


def compute_pyramid_stats(
    bands: list[Any],
    left_label: str = "Left",
    right_label: str = "Right",
) -> dict[str, Any]:
    """Compute left/right totals, shares, per-band balance deltas, and symmetry index."""
    norm = _normalize_bands(bands)
    left_total = sum(b["left"] for b in norm)
    right_total = sum(b["right"] for b in norm)
    grand = left_total + right_total
    if grand <= 0:
        raise ValueError("Total count across bands must be greater than zero")

    details: list[dict[str, Any]] = []
    abs_diff_sum = 0.0
    for b in norm:
        pair_sum = b["left"] + b["right"]
        delta = b["right"] - b["left"]
        abs_diff_sum += abs(delta)
        skew = (abs(delta) / pair_sum) if pair_sum > 0 else 0.0
        details.append({
            "label": b["label"],
            "left": round(b["left"], 4),
            "right": round(b["right"], 4),
            "delta": round(delta, 4),
            "pair_total": round(pair_sum, 4),
            "skew": round(skew, 4),
        })

    symmetry = round(max(0.0, 1.0 - (abs_diff_sum / grand)), 4)
    return {
        "left_label": str(left_label),
        "right_label": str(right_label),
        "left_total": round(left_total, 4),
        "right_total": round(right_total, 4),
        "grand_total": round(grand, 4),
        "left_share_pct": round((left_total / grand) * 100.0, 2),
        "right_share_pct": round((right_total / grand) * 100.0, 2),
        "net_delta": round(right_total - left_total, 4),
        "symmetry_index": symmetry,
        "bands": details,
    }


def detect_cohort_skew(
    bands: list[Any],
    skew_threshold: float = 0.15,
    left_label: str = "Left",
    right_label: str = "Right",
) -> dict[str, Any]:
    """Flag bands exceeding skew_threshold and identify dominant leaning side."""
    th = float(skew_threshold)
    if not (0.0 <= th <= 1.0):
        raise ValueError("skew_threshold must be between 0 and 1")
    stats = compute_pyramid_stats(bands, left_label=left_label, right_label=right_label)
    flagged = []
    for b in stats["bands"]:
        if b["skew"] >= th:
            lean = stats["right_label"] if b["delta"] > 0 else (stats["left_label"] if b["delta"] < 0 else "balanced")
            flagged.append({"label": b["label"], "skew": b["skew"], "delta": b["delta"], "leans": lean})
    most_skewed = max(stats["bands"], key=lambda b: b["skew"])["label"]
    overall = stats["right_label"] if stats["net_delta"] > 0 else (stats["left_label"] if stats["net_delta"] < 0 else "balanced")
    return {
        "skew_threshold": th,
        "flagged_count": len(flagged),
        "flagged_bands": flagged,
        "most_skewed_band": most_skewed,
        "overall_leaning": overall,
    }


def normalize_pyramid_mode(bands: list[Any], mode: str = "count") -> dict[str, Any]:
    """Normalize pyramid values for count, total_pct, or side_pct mode."""
    m_key = (mode or "count").strip().lower()
    if m_key not in {"count", "total_pct", "side_pct"}:
        raise ValueError("mode must be 'count', 'total_pct', or 'side_pct'")
    stats = compute_pyramid_stats(bands)
    lt = stats["left_total"] or 1.0
    rt = stats["right_total"] or 1.0
    gt = stats["grand_total"] or 1.0
    rows = []
    for b in stats["bands"]:
        if m_key == "count":
            lv, rv = b["left"], b["right"]
        elif m_key == "total_pct":
            lv, rv = (b["left"] / gt) * 100.0, (b["right"] / gt) * 100.0
        else:
            lv, rv = (b["left"] / lt) * 100.0, (b["right"] / rt) * 100.0
        rows.append({"label": b["label"], "left": round(lv, 2), "right": round(rv, 2), "raw_left": b["left"], "raw_right": b["right"], "delta": b["delta"]})
    max_v = max(max(r["left"], r["right"]) for r in rows) or 1.0
    return {"mode": m_key, "max_value": round(max_v, 2), "rows": rows}


def export_pyramid_table(
    bands: list[Any],
    left_label: str = "Left",
    right_label: str = "Right",
) -> dict[str, Any]:
    """Export comparison rows and Markdown summary table."""
    stats = compute_pyramid_stats(bands, left_label=left_label, right_label=right_label)
    md = [
        f"| Band | {stats['left_label']} | {stats['right_label']} | Delta | Skew |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for b in stats["bands"]:
        d_str = f"+{_fmt_num(b['delta'])}" if b["delta"] > 0 else _fmt_num(b["delta"])
        md.append(f"| {b['label']} | {_fmt_num(b['left'])} | {_fmt_num(b['right'])} | {d_str} | {b['skew']*100:.1f}% |")
    return {"symmetry_index": stats["symmetry_index"], "rows": stats["bands"], "markdown": "\n".join(md)}


def render_pyramid_svg(
    bands: list[Any],
    left_label: str = "Left",
    right_label: str = "Right",
    mode: str = "count",
    title: str = "Cohort Pyramid",
    theme: str = "light",
    width: int = 700,
    height: int = 400,
) -> dict[str, Any]:
    """Render an accessible dark/light diverging mirror-bar pyramid SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    stats = compute_pyramid_stats(bands, left_label=left_label, right_label=right_label)
    norm = normalize_pyramid_mode(bands, mode=mode)
    rows = norm["rows"]
    w, h = max(420, int(width)), max(280, int(height))
    top, bottom = 68.0, 52.0
    center_gap = 88.0
    side_pad = 36.0
    half_w = (w - side_pad * 2 - center_gap) * 0.5
    cx = w * 0.5
    left_edge = cx - center_gap * 0.5
    right_edge = cx + center_gap * 0.5
    row_slot = (h - top - bottom) / len(rows)
    bar_h = max(10.0, min(28.0, row_slot * 0.68))
    max_v = norm["max_value"]
    unit = "%" if norm["mode"] != "count" else ""

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="py-title py-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="py-title">{_esc(title)}</title>',
        f'<desc id="py-desc">Pyramid chart comparing {stats["left_label"]} ({stats["left_total"]}) vs {stats["right_label"]} ({stats["right_total"]}) across {len(rows)} bands.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{_esc(stats["left_label"])}: {_fmt_num(stats["left_total"])} ({stats["left_share_pct"]:.1f}%) | {_esc(stats["right_label"])}: {_fmt_num(stats["right_total"])} ({stats["right_share_pct"]:.1f}%) | symmetry: {stats["symmetry_index"]:.2f}</text>',
        f'<text x="{left_edge - half_w * 0.5:.1f}" y="{top - 10:.1f}" text-anchor="middle" fill="{th["left"]}" font-size="11.5" font-weight="700">{_esc(stats["left_label"])}</text>',
        f'<text x="{right_edge + half_w * 0.5:.1f}" y="{top - 10:.1f}" text-anchor="middle" fill="{th["right"]}" font-size="11.5" font-weight="700">{_esc(stats["right_label"])}</text>',
    ]

    # Symmetric vertical guide ticks
    for frac in (0.5, 1.0):
        dx = frac * half_w
        parts.append(f'<line x1="{left_edge - dx:.1f}" y1="{top:.1f}" x2="{left_edge - dx:.1f}" y2="{h - bottom:.1f}" stroke="{th["grid"]}" stroke-width="1" stroke-dasharray="3 3"/>')
        parts.append(f'<line x1="{right_edge + dx:.1f}" y1="{top:.1f}" x2="{right_edge + dx:.1f}" y2="{h - bottom:.1f}" stroke="{th["grid"]}" stroke-width="1" stroke-dasharray="3 3"/>')
        tick_lbl = f"{_fmt_num(max_v * frac)}{unit}"
        parts.append(f'<text x="{left_edge - dx:.1f}" y="{h - bottom + 14:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9">{tick_lbl}</text>')
        parts.append(f'<text x="{right_edge + dx:.1f}" y="{h - bottom + 14:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9">{tick_lbl}</text>')

    for idx, r in enumerate(rows):
        ymid = top + (idx + 0.5) * row_slot
        by = ymid - bar_h * 0.5
        lw = (r["left"] / max_v) * half_w
        rw = (r["right"] / max_v) * half_w
        tip_l = f"{r['label']} - {stats['left_label']}: {_fmt_num(r['left'])}{unit}"
        tip_r = f"{r['label']} - {stats['right_label']}: {_fmt_num(r['right'])}{unit} (delta {r['delta']:+.1f})"
        parts.append(f'<rect x="{left_edge - lw:.1f}" y="{by:.1f}" width="{lw:.1f}" height="{bar_h:.1f}" rx="2" fill="{th["left"]}"><title>{_esc(tip_l)}</title></rect>')
        parts.append(f'<rect x="{right_edge:.1f}" y="{by:.1f}" width="{rw:.1f}" height="{bar_h:.1f}" rx="2" fill="{th["right"]}"><title>{_esc(tip_r)}</title></rect>')
        parts.append(f'<text x="{cx:.1f}" y="{ymid + 3.5:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="10.5" font-weight="600">{_esc(r["label"])}</text>')
        # Inline value hints near bar outer ends
        if lw > 26:
            parts.append(f'<text x="{left_edge - lw + 5:.1f}" y="{ymid + 3.5:.1f}" fill="#ffffff" font-size="9">{_fmt_num(r["left"])}{unit}</text>')
        if rw > 26:
            parts.append(f'<text x="{right_edge + rw - 5:.1f}" y="{ymid + 3.5:.1f}" text-anchor="end" fill="#ffffff" font-size="9">{_fmt_num(r["right"])}{unit}</text>')

    parts.append(f'<line x1="{left_edge:.1f}" y1="{top:.1f}" x2="{left_edge:.1f}" y2="{h - bottom:.1f}" stroke="{th["muted"]}" stroke-width="1"/>')
    parts.append(f'<line x1="{right_edge:.1f}" y1="{top:.1f}" x2="{right_edge:.1f}" y2="{h - bottom:.1f}" stroke="{th["muted"]}" stroke-width="1"/>')
    parts.append("</svg>")
    return {
        "band_count": len(rows),
        "mode": norm["mode"],
        "symmetry_index": stats["symmetry_index"],
        "net_delta": stats["net_delta"],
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
        if name == "compute_pyramid_stats":
            res = compute_pyramid_stats(
                payload["bands"],
                left_label=str(payload.get("left_label", "Left")),
                right_label=str(payload.get("right_label", "Right")),
            )
        elif name == "detect_cohort_skew":
            res = detect_cohort_skew(
                payload["bands"],
                skew_threshold=float(payload.get("skew_threshold", 0.15)),
                left_label=str(payload.get("left_label", "Left")),
                right_label=str(payload.get("right_label", "Right")),
            )
        elif name == "normalize_pyramid_mode":
            res = normalize_pyramid_mode(payload["bands"], mode=str(payload.get("mode", "count")))
        elif name == "render_pyramid_svg":
            res = render_pyramid_svg(
                payload["bands"],
                left_label=str(payload.get("left_label", "Left")),
                right_label=str(payload.get("right_label", "Right")),
                mode=str(payload.get("mode", "count")),
                title=str(payload.get("title", "Cohort Pyramid")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 700)), height=int(payload.get("height", 400)),
            )
        elif name == "export_pyramid_table":
            res = export_pyramid_table(
                payload["bands"],
                left_label=str(payload.get("left_label", "Left")),
                right_label=str(payload.get("right_label", "Right")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Pyramid and mirror-bar SVG generator")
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
