"""Pure-stdlib bridge/waterfall variance chart SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-chart-waterfall-ui"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "axis": "#94a3b8",
        "text": "#0f172a",
        "muted": "#64748b",
        "pos": "#059669",
        "neg": "#dc2626",
        "total": "#2563eb",
        "conn": "#94a3b8",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "axis": "#64748b",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "pos": "#34d399",
        "neg": "#f87171",
        "total": "#60a5fa",
        "conn": "#64748b",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_waterfall_steps",
        "description": "Resolve running cumulative totals, floating bar bounds, and delta roles.",
        "inputSchema": {
            "type": "object",
            "properties": {"steps": {"type": "array", "items": {"type": "object"}}},
            "required": ["steps"],
        },
    },
    {
        "name": "render_waterfall_svg",
        "description": "Render an accessible dark/light waterfall bridge variance chart SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "unit": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "find_variance_drivers",
        "description": "Rank top positive and negative variance contributors in a bridge chart.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "verify_bridge_reconciliation",
        "description": "Verify whether declared total/subtotal anchors match cumulative sums.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "tolerance": {"type": "number"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "export_waterfall_markdown",
        "description": "Export a GFM Markdown waterfall variance bridge table.",
        "inputSchema": {
            "type": "object",
            "properties": {"steps": {"type": "array", "items": {"type": "object"}}},
            "required": ["steps"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt(v: float, unit: str = "") -> str:
    s = str(int(round(v))) if abs(v - round(v)) < 1e-9 else f"{v:.2f}".rstrip("0").rstrip(".")
    return f"{s}{unit}" if unit else s


def compute_waterfall_steps(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute running cumulative totals and floating bar bounds."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    running = 0.0
    resolved: list[dict[str, Any]] = []
    for idx, raw in enumerate(steps):
        if not isinstance(raw, dict):
            raise ValueError(f"steps[{idx}] must be an object")
        lbl = str(raw.get("label") or f"Step {idx + 1}")
        kind = str(raw.get("kind") or "delta").strip().lower()
        if kind not in ("delta", "total", "subtotal"):
            raise ValueError(f"steps[{idx}].kind must be 'delta', 'total', or 'subtotal'")

        if kind in ("total", "subtotal"):
            if idx == 0 and raw.get("value") is not None:
                val = float(raw["value"])
                if not math.isfinite(val):
                    raise ValueError(f"steps[{idx}].value must be finite")
                running = val
                start, end = 0.0, val
            elif raw.get("value") is not None:
                val = float(raw["value"])
                if not math.isfinite(val):
                    raise ValueError(f"steps[{idx}].value must be finite")
                start, end = 0.0, val
                running = val
            else:
                val = running
                start, end = 0.0, running
            role = kind
        else:
            val = float(raw["value"])
            if not math.isfinite(val):
                raise ValueError(f"steps[{idx}].value must be finite")
            start = running
            end = running + val
            running = end
            role = "increase" if val >= 0 else "decrease"
        resolved.append({
            "index": idx,
            "label": lbl,
            "kind": kind,
            "role": role,
            "value": round(val, 4),
            "start": round(start, 4),
            "end": round(end, 4),
            "running_after": round(running, 4),
        })
    return {
        "step_count": len(resolved),
        "starting_value": resolved[0]["end"],
        "ending_total": resolved[-1]["end"],
        "net_change": round(resolved[-1]["end"] - resolved[0]["end"], 4),
        "steps": resolved,
    }


def verify_bridge_reconciliation(steps: list[dict[str, Any]], tolerance: float = 1e-4) -> dict[str, Any]:
    """Check whether declared total/subtotal anchors match cumulative delta sums."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    running = 0.0
    mismatches: list[dict[str, Any]] = []
    for idx, raw in enumerate(steps):
        lbl = str(raw.get("label") or f"Step {idx + 1}")
        kind = str(raw.get("kind") or "delta").strip().lower()
        if idx == 0 and kind in ("total", "subtotal") and raw.get("value") is not None:
            running = float(raw["value"])
            continue
        if kind == "delta":
            running += float(raw["value"])
        elif raw.get("value") is not None:
            declared = float(raw["value"])
            diff = declared - running
            if abs(diff) > float(tolerance):
                mismatches.append({
                    "index": idx,
                    "label": lbl,
                    "expected": round(running, 4),
                    "declared": round(declared, 4),
                    "variance": round(diff, 4),
                })
            running = declared
    return {
        "reconciled": len(mismatches) == 0,
        "mismatch_count": len(mismatches),
        "computed_end": round(running, 4),
        "mismatches": mismatches,
    }


def find_variance_drivers(steps: list[dict[str, Any]], top_k: int = 3) -> dict[str, Any]:
    """Rank largest positive and negative delta drivers."""
    data = compute_waterfall_steps(steps)
    deltas = [s for s in data["steps"] if s["kind"] == "delta"]
    k = max(1, int(top_k))
    pos = sorted([d for d in deltas if d["value"] > 0], key=lambda x: x["value"], reverse=True)[:k]
    neg = sorted([d for d in deltas if d["value"] < 0], key=lambda x: x["value"])[:k]
    return {
        "positive_sum": round(sum(d["value"] for d in deltas if d["value"] > 0), 4),
        "negative_sum": round(sum(d["value"] for d in deltas if d["value"] < 0), 4),
        "top_positive": pos,
        "top_negative": neg,
    }


def export_waterfall_markdown(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Export GFM Markdown waterfall variance bridge table."""
    data = compute_waterfall_steps(steps)
    lines = [
        "| Step | Type | Delta / Value | Running Total |",
        "| --- | --- | ---: | ---: |",
    ]
    for s in data["steps"]:
        val_txt = f"{s['value']:+g}" if s["kind"] == "delta" else f"{s['value']:g}"
        lines.append(f"| {s['label']} | {s['role']} | {val_txt} | {s['running_after']:g} |")
    return {"step_count": data["step_count"], "markdown": "\n".join(lines)}


def _nice_bounds(lo: float, hi: float) -> tuple[float, float, list[float]]:
    lo = min(lo, 0.0)
    hi = max(hi, 0.0)
    if math.isclose(lo, hi, abs_tol=1e-12):
        hi = lo + 10.0
    span = hi - lo
    exp = math.floor(math.log10(span / 5.0))
    frac = (span / 5.0) / (10.0 ** exp)
    step = (1.0 if frac < 1.5 else 2.0 if frac < 3.0 else 5.0 if frac < 7.0 else 10.0) * (10.0 ** exp)
    nlo = math.floor(lo / step) * step
    nhi = math.ceil(hi / step) * step
    ticks: list[float] = []
    cur = nlo
    guard = 0
    while cur <= nhi + step * 1e-6 and guard < 40:
        ticks.append(0.0 if abs(cur) < step * 1e-9 else round(cur, 8))
        cur += step
        guard += 1
    return nlo, nhi, ticks


def render_waterfall_svg(
    steps: list[dict[str, Any]],
    title: str = "Variance Bridge",
    unit: str = "",
    theme: str = "light",
    width: int = 720,
    height: int = 420,
) -> dict[str, Any]:
    """Render an accessible dark/light waterfall variance bridge SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    data = compute_waterfall_steps(steps)
    rows = data["steps"]
    w, h = max(400, int(width)), max(260, int(height))
    left, right, top, bottom = 64.0, 24.0, 58.0, 54.0
    pw, ph = w - left - right, h - top - bottom

    all_y = [v for r in rows for v in (r["start"], r["end"])]
    lo, hi, ticks = _nice_bounds(min(all_y), max(all_y))
    span = hi - lo

    def y_pos(v: float) -> float:
        return top + ph - ((v - lo) / span) * ph

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="wf-title wf-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="wf-title">{_esc(title)}</title>',
        f'<desc id="wf-desc">Waterfall bridge with {len(rows)} steps ending at {_fmt(data["ending_total"], unit)}.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]
    for tk in ticks:
        yt = y_pos(tk)
        parts.append(f'<line x1="{left}" y1="{yt:.1f}" x2="{left + pw}" y2="{yt:.1f}" stroke="{th["grid"]}"/>')
        parts.append(f'<text x="{left - 8}" y="{yt + 3.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="10">{_fmt(tk)}</text>')
    y0 = y_pos(0.0)
    parts.append(f'<line x1="{left}" y1="{y0:.1f}" x2="{left + pw}" y2="{y0:.1f}" stroke="{th["axis"]}" stroke-width="1.3"/>')

    slot = pw / len(rows)
    bw = min(68.0, slot * 0.62)
    prev_end_x: float | None = None
    prev_end_y: float | None = None
    for idx, r in enumerate(rows):
        bx = left + idx * slot + (slot - bw) / 2.0
        y1 = y_pos(max(r["start"], r["end"]))
        y2 = y_pos(min(r["start"], r["end"]))
        bh = max(2.0, y2 - y1)
        col = th["total"] if r["kind"] in ("total", "subtotal") else (th["pos"] if r["value"] >= 0 else th["neg"])
        if prev_end_x is not None and prev_end_y is not None:
            parts.append(f'<line x1="{prev_end_x:.1f}" y1="{prev_end_y:.1f}" x2="{bx:.1f}" y2="{prev_end_y:.1f}" stroke="{th["conn"]}" stroke-width="1" stroke-dasharray="3,2"/>')
        lbl_val = (f"+{_fmt(r['value'], unit)}" if r["value"] > 0 else _fmt(r["value"], unit)) if r["kind"] == "delta" else _fmt(r["value"], unit)
        tip = f"{r['label']}: {lbl_val} (running {_fmt(r['running_after'], unit)})"
        parts.append(f'<rect x="{bx:.1f}" y="{y1:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3" fill="{col}"><title>{_esc(tip)}</title></rect>')
        vy = y1 - 6 if r["end"] >= r["start"] else y2 + 13
        parts.append(f'<text x="{bx + bw / 2:.1f}" y="{vy:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="10" font-weight="600">{_esc(lbl_val)}</text>')
        parts.append(f'<text x="{bx + bw / 2:.1f}" y="{top + ph + 18}" text-anchor="middle" fill="{th["text"]}" font-size="10.5">{_esc(r["label"])}</text>')
        prev_end_x = bx + bw
        prev_end_y = y_pos(r["end"])

    parts.append("</svg>")
    return {
        "step_count": len(rows),
        "ending_total": data["ending_total"],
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
        if name == "compute_waterfall_steps":
            res = compute_waterfall_steps(payload["steps"])
        elif name == "render_waterfall_svg":
            res = render_waterfall_svg(
                payload["steps"],
                title=str(payload.get("title", "Variance Bridge")),
                unit=str(payload.get("unit", "")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 720)),
                height=int(payload.get("height", 420)),
            )
        elif name == "find_variance_drivers":
            res = find_variance_drivers(payload["steps"], top_k=int(payload.get("top_k", 3)))
        elif name == "verify_bridge_reconciliation":
            res = verify_bridge_reconciliation(payload["steps"], tolerance=float(payload.get("tolerance", 1e-4)))
        elif name == "export_waterfall_markdown":
            res = export_waterfall_markdown(payload["steps"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Waterfall bridge chart SVG generator")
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
