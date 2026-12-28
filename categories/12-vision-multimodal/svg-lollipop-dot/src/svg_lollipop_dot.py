"""Pure-stdlib Cleveland dot-plot and dual-cohort lollipop/dumbbell SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-lollipop-dot"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "stem": "#94a3b8",
        "first": "#64748b",
        "second": "#2563eb",
        "pos": "#059669",
        "neg": "#dc2626",
        "text": "#0f172a",
        "muted": "#64748b",
        "dot_stroke": "#ffffff",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "stem": "#64748b",
        "first": "#94a3b8",
        "second": "#60a5fa",
        "pos": "#34d399",
        "neg": "#f87171",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "dot_stroke": "#0f172a",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_lollipop_stats",
        "description": "Compute sorted lollipop items or dual-cohort dumbbell deltas and absolute gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "sort_by": {"type": "string", "enum": ["gap", "delta", "second", "input"]},
            },
            "required": ["items"],
        },
    },
    {
        "name": "find_largest_gaps",
        "description": "Return top-K widest gaps and mean absolute gap across dual-cohort items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "top_k": {"type": "integer"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "rank_cohort_summary",
        "description": "Count improved, declined, and tied categories between two cohorts.",
        "inputSchema": {
            "type": "object",
            "properties": {"items": {"type": "array"}},
            "required": ["items"],
        },
    },
    {
        "name": "render_lollipop_svg",
        "description": "Render an accessible dark/light lollipop or Cleveland dumbbell gap SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "mode": {"type": "string", "enum": ["lollipop", "dumbbell"]},
                "sort_by": {"type": "string", "enum": ["gap", "delta", "second", "input"]},
                "first_label": {"type": "string"},
                "second_label": {"type": "string"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "export_lollipop_markdown",
        "description": "Export comparison items and deltas as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "first_label": {"type": "string"},
                "second_label": {"type": "string"},
            },
            "required": ["items"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.1f}".rstrip("0").rstrip(".") or "0"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _normalize_items(items: list[Any]) -> tuple[list[dict[str, Any]], bool]:
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    out: list[dict[str, Any]] = []
    is_dual = False
    for idx, raw in enumerate(items):
        if isinstance(raw, dict):
            lbl = str(raw.get("label") or f"Item {idx + 1}").strip()
            if "first" in raw and "second" in raw:
                v1, v2 = float(raw["first"]), float(raw["second"])
                is_dual = True
            elif "baseline" in raw and "current" in raw:
                v1, v2 = float(raw["baseline"]), float(raw["current"])
                is_dual = True
            elif "value" in raw:
                v1, v2 = 0.0, float(raw["value"])
            else:
                raise ValueError(f"items[{idx}] requires 'value' or 'first'/'second'")
        elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
            lbl = str(raw[0]).strip()
            if len(raw) >= 3:
                v1, v2 = float(raw[1]), float(raw[2])
                is_dual = True
            else:
                v1, v2 = 0.0, float(raw[1])
        else:
            raise ValueError(f"items[{idx}] must be an object or [label, val, val2?]")
        if not lbl or not (math.isfinite(v1) and math.isfinite(v2)):
            raise ValueError(f"items[{idx}] contains invalid label or non-finite value")
        delta = v2 - v1
        pct = ((delta / abs(v1)) * 100.0) if (is_dual and abs(v1) > 1e-12) else None
        out.append({
            "label": lbl,
            "first": round(v1, 4),
            "second": round(v2, 4),
            "delta": round(delta, 4),
            "abs_gap": round(abs(delta), 4),
            "delta_pct": round(pct, 2) if pct is not None else None,
        })
    return out, is_dual


def compute_lollipop_stats(items: list[Any], sort_by: str = "gap") -> dict[str, Any]:
    """Compute sorted lollipop items or dual-cohort dumbbell deltas."""
    sk = (sort_by or "gap").strip().lower()
    if sk not in {"gap", "delta", "second", "input"}:
        raise ValueError("sort_by must be 'gap', 'delta', 'second', or 'input'")
    norm, is_dual = _normalize_items(items)
    if sk == "gap":
        norm.sort(key=lambda r: (-r["abs_gap"], r["label"]))
    elif sk == "delta":
        norm.sort(key=lambda r: (-r["delta"], r["label"]))
    elif sk == "second":
        norm.sort(key=lambda r: (-r["second"], r["label"]))
    return {"item_count": len(norm), "is_dual": is_dual, "sort_by": sk, "items": norm}


def find_largest_gaps(items: list[Any], top_k: int = 3) -> dict[str, Any]:
    """Return top-K widest gaps and mean absolute gap."""
    data = compute_lollipop_stats(items, sort_by="gap")
    rows = data["items"]
    k = max(1, min(len(rows), int(top_k)))
    mean_gap = sum(r["abs_gap"] for r in rows) / len(rows)
    return {
        "mean_abs_gap": round(mean_gap, 4),
        "top_k": k,
        "largest_gaps": rows[:k],
    }


def rank_cohort_summary(items: list[Any]) -> dict[str, Any]:
    """Summarize improved, declined, and tied counts."""
    data = compute_lollipop_stats(items, sort_by="delta")
    rows = data["items"]
    improved = sum(1 for r in rows if r["delta"] > 0)
    declined = sum(1 for r in rows if r["delta"] < 0)
    tied = len(rows) - improved - declined
    return {
        "item_count": len(rows),
        "improved_count": improved,
        "declined_count": declined,
        "tied_count": tied,
        "best_gain": rows[0]["label"],
        "worst_drop": rows[-1]["label"],
    }


def export_lollipop_markdown(
    items: list[Any],
    first_label: str = "Baseline",
    second_label: str = "Current",
) -> dict[str, Any]:
    """Export lollipop/dumbbell stats as a Markdown table."""
    data = compute_lollipop_stats(items, sort_by="second" if not _normalize_items(items)[1] else "delta")
    if data["is_dual"]:
        md = [f"| Category | {first_label} | {second_label} | Delta |", "| --- | ---: | ---: | ---: |"]
        for r in data["items"]:
            d_str = f"+{_fmt_num(r['delta'])}" if r["delta"] > 0 else _fmt_num(r["delta"])
            md.append(f"| {r['label']} | {_fmt_num(r['first'])} | {_fmt_num(r['second'])} | {d_str} |")
    else:
        md = ["| Category | Value |", "| --- | ---: |"]
        for r in data["items"]:
            md.append(f"| {r['label']} | {_fmt_num(r['second'])} |")
    return {"item_count": data["item_count"], "markdown": "\n".join(md)}


def render_lollipop_svg(
    items: list[Any],
    mode: str = "dumbbell",
    sort_by: str = "delta",
    first_label: str = "Baseline",
    second_label: str = "Current",
    title: str = "Lollipop & Dot Comparison",
    theme: str = "light",
    width: int = 720,
    height: int = 380,
) -> dict[str, Any]:
    """Render an accessible dark/light lollipop or Cleveland dumbbell SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    m_key = (mode or "dumbbell").strip().lower()
    if m_key not in {"lollipop", "dumbbell"}:
        raise ValueError("mode must be 'lollipop' or 'dumbbell'")
    th = _THEMES[t_key]
    data = compute_lollipop_stats(items, sort_by=sort_by)
    rows = data["items"]
    dual = (m_key == "dumbbell" and data["is_dual"])

    all_v = [r["second"] for r in rows] + ([r["first"] for r in rows] if dual else [0.0])
    v_lo, v_hi = min(all_v), max(all_v)
    span = max(1e-3, v_hi - v_lo)
    v_lo -= span * 0.08
    v_hi += span * 0.1

    w = max(440, int(width))
    left, right, top, bottom = 132.0, 86.0, 66.0, 48.0
    row_h = max(26.0, min(42.0, (max(260, int(height)) - top - bottom) / len(rows)))
    h = int(top + row_h * len(rows) + bottom)
    plot_w = w - left - right

    def sx(v: float) -> float:
        return left + ((v - v_lo) / (v_hi - v_lo)) * plot_w

    sub = f"{len(rows)} categories | mode: {'dumbbell' if dual else 'lollipop'} | sorted by {data['sort_by']}"
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="ll-title ll-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="ll-title">{_esc(title)}</title>',
        f'<desc id="ll-desc">{_esc(sub)}</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{_esc(sub)}</text>',
    ]

    for ti in range(5):
        xv = v_lo + (ti / 4.0) * (v_hi - v_lo)
        gx = sx(xv)
        parts.append(f'<line x1="{gx:.1f}" y1="{top - 6:.1f}" x2="{gx:.1f}" y2="{top + row_h * len(rows):.1f}" stroke="{th["grid"]}" stroke-width="1" stroke-dasharray="3 3"/>')
        parts.append(f'<text x="{gx:.1f}" y="{top + row_h * len(rows) + 16:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9.5">{_fmt_num(xv)}</text>')

    for idx, r in enumerate(rows):
        yc = top + (idx + 0.5) * row_h
        lbl = r["label"] if len(r["label"]) <= 16 else r["label"][:15] + "…"
        parts.append(f'<text x="{left - 10:.1f}" y="{yc + 3.5:.1f}" text-anchor="end" fill="{th["text"]}" font-size="10.5" font-weight="600">{_esc(lbl)}</text>')
        x2 = sx(r["second"])
        if dual:
            x1 = sx(r["first"])
            d_col = th["pos"] if r["delta"] >= 0 else th["neg"]
            tip = f"{r['label']}: {first_label}={_fmt_num(r['first'])}, {second_label}={_fmt_num(r['second'])} (delta {r['delta']:+g})"
            parts.append(f'<line x1="{x1:.1f}" y1="{yc:.1f}" x2="{x2:.1f}" y2="{yc:.1f}" stroke="{d_col}" stroke-width="2.6" stroke-linecap="round"/>')
            parts.append(f'<circle cx="{x1:.1f}" cy="{yc:.1f}" r="4.8" fill="{th["first"]}" stroke="{th["dot_stroke"]}" stroke-width="1.2"><title>{_esc(first_label)}: {_fmt_num(r["first"])}</title></circle>')
            parts.append(f'<circle cx="{x2:.1f}" cy="{yc:.1f}" r="5.4" fill="{th["second"]}" stroke="{th["dot_stroke"]}" stroke-width="1.2"><title>{_esc(tip)}</title></circle>')
            d_str = f"+{_fmt_num(r['delta'])}" if r["delta"] > 0 else _fmt_num(r["delta"])
            parts.append(f'<text x="{left + plot_w + 10:.1f}" y="{yc + 3.5:.1f}" fill="{d_col}" font-size="9.5" font-weight="600">{_esc(d_str)}</text>')
        else:
            x0 = sx(0.0 if v_lo <= 0.0 <= v_hi else v_lo)
            tip = f"{r['label']}: {_fmt_num(r['second'])}"
            parts.append(f'<line x1="{x0:.1f}" y1="{yc:.1f}" x2="{x2:.1f}" y2="{yc:.1f}" stroke="{th["stem"]}" stroke-width="2.2"/>')
            parts.append(f'<circle cx="{x2:.1f}" cy="{yc:.1f}" r="5.4" fill="{th["second"]}" stroke="{th["dot_stroke"]}" stroke-width="1.2"><title>{_esc(tip)}</title></circle>')
            parts.append(f'<text x="{left + plot_w + 10:.1f}" y="{yc + 3.5:.1f}" fill="{th["muted"]}" font-size="9.5" font-weight="600">{_fmt_num(r["second"])}</text>')

    if dual:
        ly = h - 14.0
        parts.append(f'<circle cx="24" cy="{ly - 4:.1f}" r="4.2" fill="{th["first"]}"/>')
        parts.append(f'<text x="33" y="{ly:.1f}" fill="{th["muted"]}" font-size="9.5">{_esc(first_label)}</text>')
        parts.append(f'<circle cx="110" cy="{ly - 4:.1f}" r="4.2" fill="{th["second"]}"/>')
        parts.append(f'<text x="119" y="{ly:.1f}" fill="{th["muted"]}" font-size="9.5">{_esc(second_label)}</text>')
    parts.append("</svg>")
    return {
        "item_count": len(rows),
        "mode": "dumbbell" if dual else "lollipop",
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
        if name == "compute_lollipop_stats":
            res = compute_lollipop_stats(payload["items"], sort_by=str(payload.get("sort_by", "gap")))
        elif name == "find_largest_gaps":
            res = find_largest_gaps(payload["items"], top_k=int(payload.get("top_k", 3)))
        elif name == "rank_cohort_summary":
            res = rank_cohort_summary(payload["items"])
        elif name == "render_lollipop_svg":
            res = render_lollipop_svg(
                payload["items"],
                mode=str(payload.get("mode", "dumbbell")),
                sort_by=str(payload.get("sort_by", "delta")),
                first_label=str(payload.get("first_label", "Baseline")),
                second_label=str(payload.get("second_label", "Current")),
                title=str(payload.get("title", "Lollipop & Dot Comparison")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 720)), height=int(payload.get("height", 380)),
            )
        elif name == "export_lollipop_markdown":
            res = export_lollipop_markdown(
                payload["items"],
                first_label=str(payload.get("first_label", "Baseline")),
                second_label=str(payload.get("second_label", "Current")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Lollipop and Cleveland dot SVG generator")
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
