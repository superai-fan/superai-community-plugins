"""Pure-stdlib before-vs-after slopegraph and dumbbell variance SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-chart-slope-graph"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "text": "#0f172a",
        "muted": "#64748b",
        "up": "#059669",
        "down": "#dc2626",
        "flat": "#64748b",
        "before": "#94a3b8",
        "after": "#2563eb",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "up": "#34d399",
        "down": "#f87171",
        "flat": "#94a3b8",
        "before": "#64748b",
        "after": "#60a5fa",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_slope_metrics",
        "description": "Compute deltas, % change, before/after rankings, rank shifts, and biggest movers.",
        "inputSchema": {
            "type": "object",
            "properties": {"items": {"type": "array", "items": {"type": "object"}}},
            "required": ["items"],
        },
    },
    {
        "name": "find_rank_swaps",
        "description": "Detect pairs of items whose relative order flipped between before and after.",
        "inputSchema": {
            "type": "object",
            "properties": {"items": {"type": "array", "items": {"type": "object"}}},
            "required": ["items"],
        },
    },
    {
        "name": "render_slopegraph_svg",
        "description": "Render an accessible dark/light two-period slopegraph SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "before_label": {"type": "string"},
                "after_label": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "render_dumbbell_svg",
        "description": "Render an accessible dark/light horizontal dumbbell variance SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "before_label": {"type": "string"},
                "after_label": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "export_slope_markdown",
        "description": "Export a GFM Markdown before-vs-after comparison table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "before_label": {"type": "string"},
                "after_label": {"type": "string"},
            },
            "required": ["items"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt(v: float) -> str:
    return str(int(round(v))) if abs(v - round(v)) < 1e-9 else f"{v:.2f}".rstrip("0").rstrip(".")


def compute_slope_metrics(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute deltas, % change, rankings, rank shifts, and top movers."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict) or "before" not in raw or "after" not in raw:
            raise ValueError(f"items[{idx}] requires 'before' and 'after'")
        b, a = float(raw["before"]), float(raw["after"])
        if not (math.isfinite(b) and math.isfinite(a)):
            raise ValueError(f"items[{idx}] values must be finite")
        delta = a - b
        pct = round((delta / abs(b)) * 100.0, 2) if abs(b) > 1e-12 else 0.0
        norm.append({
            "label": str(raw.get("label") or f"Item {idx + 1}"),
            "before": round(b, 4),
            "after": round(a, 4),
            "delta": round(delta, 4),
            "delta_pct": pct,
            "direction": "up" if delta > 1e-9 else ("down" if delta < -1e-9 else "flat"),
        })

    rank_before = {x["label"]: r + 1 for r, x in enumerate(sorted(norm, key=lambda i: i["before"], reverse=True))}
    rank_after = {x["label"]: r + 1 for r, x in enumerate(sorted(norm, key=lambda i: i["after"], reverse=True))}
    for x in norm:
        x["rank_before"] = rank_before[x["label"]]
        x["rank_after"] = rank_after[x["label"]]
        x["rank_shift"] = rank_before[x["label"]] - rank_after[x["label"]]  # positive = moved up

    gainer = max(norm, key=lambda x: x["delta"])
    decliner = min(norm, key=lambda x: x["delta"])
    return {
        "item_count": len(norm),
        "biggest_gainer": gainer["label"],
        "biggest_decliner": decliner["label"],
        "items": norm,
    }


def find_rank_swaps(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect pairs of items whose relative order swapped between before and after."""
    rows = compute_slope_metrics(items)["items"]
    swaps = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i], rows[j]
            before_cmp = a["before"] - b["before"]
            after_cmp = a["after"] - b["after"]
            if before_cmp * after_cmp < 0:
                winner = a["label"] if after_cmp > 0 else b["label"]
                overtook = b["label"] if after_cmp > 0 else a["label"]
                swaps.append({"winner": winner, "overtook": overtook})
    return {"swap_count": len(swaps), "swaps": swaps}


def export_slope_markdown(
    items: list[dict[str, Any]],
    before_label: str = "Before",
    after_label: str = "After",
) -> dict[str, Any]:
    """Export GFM Markdown comparison table."""
    rows = compute_slope_metrics(items)["items"]
    lines = [
        f"| Item | {before_label} | {after_label} | Delta | Rank Shift |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        lines.append(f"| {r['label']} | {_fmt(r['before'])} | {_fmt(r['after'])} | {r['delta']:+g} ({r['delta_pct']:+.1f}%) | {r['rank_before']}→{r['rank_after']} |")
    return {"item_count": len(rows), "markdown": "\n".join(lines)}


def render_slopegraph_svg(
    items: list[dict[str, Any]],
    title: str = "Slopegraph Comparison",
    before_label: str = "Before",
    after_label: str = "After",
    theme: str = "light",
    width: int = 620,
    height: int = 420,
) -> dict[str, Any]:
    """Render an accessible dark/light two-period slopegraph SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    data = compute_slope_metrics(items)
    rows = data["items"]
    w, h = max(380, int(width)), max(260, int(height))
    x_l, x_r = w * 0.30, w * 0.70
    top, bot = 80.0, h - 32.0
    all_v = [v for r in rows for v in (r["before"], r["after"])]
    lo, hi = min(all_v), max(all_v)
    span = hi - lo if not math.isclose(hi, lo) else 1.0

    def sy(v: float) -> float:
        return bot - ((v - lo) / span) * (bot - top)

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="sg-title sg-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="sg-title">{_esc(title)}</title>',
        f'<desc id="sg-desc">Slopegraph comparing {before_label} vs {after_label} for {len(rows)} items.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<line x1="{x_l:.1f}" y1="{top - 10}" x2="{x_l:.1f}" y2="{bot + 8}" stroke="{th["grid"]}" stroke-width="1.4"/>',
        f'<line x1="{x_r:.1f}" y1="{top - 10}" x2="{x_r:.1f}" y2="{bot + 8}" stroke="{th["grid"]}" stroke-width="1.4"/>',
        f'<text x="{x_l:.1f}" y="{top - 18}" text-anchor="middle" fill="{th["muted"]}" font-size="11.5" font-weight="600">{_esc(before_label)}</text>',
        f'<text x="{x_r:.1f}" y="{top - 18}" text-anchor="middle" fill="{th["muted"]}" font-size="11.5" font-weight="600">{_esc(after_label)}</text>',
    ]
    movers = {data["biggest_gainer"], data["biggest_decliner"]}
    for r in rows:
        y1, y2 = sy(r["before"]), sy(r["after"])
        col = th["up"] if r["direction"] == "up" else (th["down"] if r["direction"] == "down" else th["flat"])
        sw = 2.8 if r["label"] in movers else 1.7
        tip = f"{r['label']}: {_fmt(r['before'])} -> {_fmt(r['after'])} ({r['delta']:+g})"
        parts.append(f'<g><title>{_esc(tip)}</title>')
        parts.append(f'<line x1="{x_l:.1f}" y1="{y1:.1f}" x2="{x_r:.1f}" y2="{y2:.1f}" stroke="{col}" stroke-width="{sw}"/>')
        parts.append(f'<circle cx="{x_l:.1f}" cy="{y1:.1f}" r="4.2" fill="{col}"/>')
        parts.append(f'<circle cx="{x_r:.1f}" cy="{y2:.1f}" r="4.2" fill="{col}"/>')
        parts.append(f'<text x="{x_l - 10:.1f}" y="{y1 + 4:.1f}" text-anchor="end" fill="{th["text"]}" font-size="11">{_esc(r["label"])} ({_fmt(r["before"])})</text>')
        parts.append(f'<text x="{x_r + 10:.1f}" y="{y2 + 4:.1f}" text-anchor="start" fill="{th["text"]}" font-size="11">{_fmt(r["after"])} ({r["delta"]:+g})</text>')
        parts.append("</g>")
    parts.append("</svg>")
    return {"item_count": len(rows), "width": w, "height": h, "theme": t_key, "accessible": True, "svg": "\n".join(parts)}


def render_dumbbell_svg(
    items: list[dict[str, Any]],
    title: str = "Dumbbell Comparison",
    before_label: str = "Before",
    after_label: str = "After",
    theme: str = "light",
    width: int = 660,
) -> dict[str, Any]:
    """Render an accessible dark/light horizontal dumbbell variance SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    rows = compute_slope_metrics(items)["items"]
    w = max(420, int(width))
    row_h = 38
    top = 64
    h = top + len(rows) * row_h + 36
    left = 132.0
    right = w - 82.0
    pw = right - left
    all_v = [v for r in rows for v in (r["before"], r["after"])]
    lo, hi = min(all_v), max(all_v)
    pad = max(1.0, (hi - lo) * 0.1)
    lo -= pad
    hi += pad

    def sx(v: float) -> float:
        return left + ((v - lo) / max(1e-9, hi - lo)) * pw

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="db-title db-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="db-title">{_esc(title)}</title>',
        f'<desc id="db-desc">Dumbbell chart comparing {before_label} vs {after_label} for {len(rows)} items.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<circle cx="24" cy="48" r="4.5" fill="{th["before"]}"/><text x="34" y="52" fill="{th["muted"]}" font-size="10.5">{_esc(before_label)}</text>',
        f'<circle cx="110" cy="48" r="4.5" fill="{th["after"]}"/><text x="120" y="52" fill="{th["muted"]}" font-size="10.5">{_esc(after_label)}</text>',
    ]
    for i, r in enumerate(rows):
        cy = top + i * row_h + row_h / 2.0
        xb, xa = sx(r["before"]), sx(r["after"])
        col = th["up"] if r["direction"] == "up" else (th["down"] if r["direction"] == "down" else th["flat"])
        tip = f"{r['label']}: {_fmt(r['before'])} -> {_fmt(r['after'])} ({r['delta']:+g})"
        parts.append(f'<line x1="{left}" y1="{cy:.1f}" x2="{right}" y2="{cy:.1f}" stroke="{th["grid"]}" stroke-width="0.8"/>')
        parts.append(f'<text x="{left - 12}" y="{cy + 4:.1f}" text-anchor="end" fill="{th["text"]}" font-size="11.5">{_esc(r["label"])}</text>')
        parts.append(f'<g><title>{_esc(tip)}</title>')
        parts.append(f'<line x1="{xb:.1f}" y1="{cy:.1f}" x2="{xa:.1f}" y2="{cy:.1f}" stroke="{col}" stroke-width="3.2" stroke-linecap="round"/>')
        parts.append(f'<circle cx="{xb:.1f}" cy="{cy:.1f}" r="5.5" fill="{th["before"]}"/>')
        parts.append(f'<circle cx="{xa:.1f}" cy="{cy:.1f}" r="5.5" fill="{th["after"]}"/>')
        parts.append("</g>")
        parts.append(f'<text x="{right + 12}" y="{cy + 4:.1f}" fill="{col}" font-size="11" font-weight="600">{r["delta"]:+g}</text>')

    parts.append("</svg>")
    return {"item_count": len(rows), "width": w, "height": h, "theme": t_key, "accessible": True, "svg": "\n".join(parts)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_slope_metrics":
            res = compute_slope_metrics(payload["items"])
        elif name == "find_rank_swaps":
            res = find_rank_swaps(payload["items"])
        elif name == "render_slopegraph_svg":
            res = render_slopegraph_svg(
                payload["items"],
                title=str(payload.get("title", "Slopegraph Comparison")),
                before_label=str(payload.get("before_label", "Before")),
                after_label=str(payload.get("after_label", "After")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 620)),
                height=int(payload.get("height", 420)),
            )
        elif name == "render_dumbbell_svg":
            res = render_dumbbell_svg(
                payload["items"],
                title=str(payload.get("title", "Dumbbell Comparison")),
                before_label=str(payload.get("before_label", "Before")),
                after_label=str(payload.get("after_label", "After")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 660)),
            )
        elif name == "export_slope_markdown":
            res = export_slope_markdown(payload["items"], str(payload.get("before_label", "Before")), str(payload.get("after_label", "After")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Slopegraph and dumbbell chart SVG generator")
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
