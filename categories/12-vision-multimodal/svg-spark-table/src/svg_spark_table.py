"""Pure-stdlib accessible SVG dashboard metric table, sparkline, and bullet renderer."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-svg-spark-table"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "surface": "#f8fafc",
        "row_alt": "#f1f5f9",
        "border": "#e2e8f0",
        "text": "#0f172a",
        "muted": "#64748b",
        "accent": "#2563eb",
        "good": "#059669",
        "good_bg": "#d1fae5",
        "bad": "#dc2626",
        "bad_bg": "#fee2e2",
        "flat": "#475569",
        "flat_bg": "#e2e8f0",
        "track": "#e2e8f0",
    },
    "dark": {
        "bg": "#0f172a",
        "surface": "#1e293b",
        "row_alt": "#172033",
        "border": "#334155",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "accent": "#60a5fa",
        "good": "#34d399",
        "good_bg": "#064e3b",
        "bad": "#f87171",
        "bad_bg": "#7f1d1d",
        "flat": "#cbd5e1",
        "flat_bg": "#334155",
        "track": "#334155",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_metric_summary",
        "description": "Compute delta %, attainment %, volatility, trend direction, and overall KPI health.",
        "inputSchema": {
            "type": "object",
            "properties": {"metrics": {"type": "array", "items": {"type": "object"}}},
            "required": ["metrics"],
        },
    },
    {
        "name": "render_spark_table_svg",
        "description": "Render an accessible dark/light KPI table SVG with inline sparklines, bullet bars, and delta badges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
            },
            "required": ["metrics"],
        },
    },
    {
        "name": "render_bullet_cards_svg",
        "description": "Render horizontal KPI bullet-bar cards SVG with target markers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "columns": {"type": "integer"},
            },
            "required": ["metrics"],
        },
    },
    {
        "name": "sort_metrics",
        "description": "Sort KPI rows by delta_pct, attainment, current, volatility, or name.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "array", "items": {"type": "object"}},
                "by": {"type": "string", "enum": ["delta_pct", "attainment", "current", "volatility", "name"]},
                "descending": {"type": "boolean"},
            },
            "required": ["metrics"],
        },
    },
    {
        "name": "export_markdown_summary",
        "description": "Render a clean GFM Markdown KPI summary table with trend arrows.",
        "inputSchema": {
            "type": "object",
            "properties": {"metrics": {"type": "array", "items": {"type": "object"}}},
            "required": ["metrics"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float, unit: str = "") -> str:
    if abs(val) >= 1_000_000:
        s = f"{val / 1_000_000:.2g}M"
    elif abs(val) >= 10_000:
        s = f"{val / 1_000:.2g}k"
    elif abs(val - round(val)) < 1e-9:
        s = str(int(round(val)))
    else:
        s = f"{val:.2f}".rstrip("0").rstrip(".")
    return f"{s}{unit}" if unit else s


def _normalize_metrics(metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(metrics, list) or not metrics:
        raise ValueError("metrics must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for idx, raw in enumerate(metrics):
        if not isinstance(raw, dict) or "name" not in raw or "current" not in raw:
            raise ValueError(f"metrics[{idx}] must include 'name' and 'current'")
        cur = float(raw["current"])
        if not math.isfinite(cur):
            raise ValueError(f"metrics[{idx}].current must be finite")
        prev = float(raw["previous"]) if raw.get("previous") is not None else cur
        target = float(raw["target"]) if raw.get("target") is not None else None
        hib = bool(raw.get("higher_is_better", True))
        unit = str(raw.get("unit", ""))
        hist_raw = raw.get("history") or [prev, cur]
        hist = [float(v) for v in hist_raw]
        if any(not math.isfinite(v) for v in hist):
            raise ValueError(f"metrics[{idx}].history must contain finite numbers")
        delta = cur - prev
        delta_pct = round((delta / abs(prev)) * 100.0, 2) if abs(prev) > 1e-12 else 0.0
        if abs(delta_pct) < 0.01:
            direction = "flat"
            sentiment = "neutral"
        else:
            direction = "up" if delta > 0 else "down"
            is_good = (delta > 0) if hib else (delta < 0)
            sentiment = "good" if is_good else "bad"
        if target is not None and abs(target) > 1e-12:
            att = round((cur / target) * 100.0, 1) if hib else round((target / max(abs(cur), 1e-9)) * 100.0, 1)
        else:
            att = None
        vol = round(statistics.pstdev(hist), 4) if len(hist) > 1 else 0.0
        rows.append({
            "name": str(raw["name"]),
            "current": cur,
            "previous": prev,
            "target": target,
            "unit": unit,
            "higher_is_better": hib,
            "history": hist,
            "delta": round(delta, 4),
            "delta_pct": delta_pct,
            "direction": direction,
            "sentiment": sentiment,
            "attainment": att,
            "volatility": vol,
        })
    return rows


def compute_metric_summary(metrics: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute per-row KPI stats and overall status summary."""
    rows = _normalize_metrics(metrics)
    good = sum(1 for r in rows if r["sentiment"] == "good")
    bad = sum(1 for r in rows if r["sentiment"] == "bad")
    on_target = sum(1 for r in rows if r["attainment"] is not None and r["attainment"] >= 100.0)
    with_target = sum(1 for r in rows if r["attainment"] is not None)
    return {
        "row_count": len(rows),
        "improving_count": good,
        "regressing_count": bad,
        "on_target_count": on_target,
        "with_target_count": with_target,
        "rows": rows,
    }


def sort_metrics(
    metrics: list[dict[str, Any]],
    by: str = "delta_pct",
    descending: bool = True,
) -> dict[str, Any]:
    """Sort KPI rows by the chosen metric field."""
    if by not in ("delta_pct", "attainment", "current", "volatility", "name"):
        raise ValueError("Unsupported sort field")
    rows = _normalize_metrics(metrics)
    if by == "name":
        rows.sort(key=lambda r: r["name"].lower(), reverse=descending)
    else:
        rows.sort(key=lambda r: (r[by] is None, -(r[by] or 0.0) if descending else (r[by] or 0.0)))
    return {"by": by, "descending": descending, "rows": rows}


def _spark_path(hist: list[float], x0: float, y0: float, w: float, h: float) -> tuple[str, tuple[float, float]]:
    lo, hi = min(hist), max(hist)
    span = hi - lo if not math.isclose(hi, lo) else 1.0
    pts = [
        (x0 + (w / 2.0 if len(hist) == 1 else i * w / (len(hist) - 1)), y0 + h - ((v - lo) / span) * h)
        for i, v in enumerate(hist)
    ]
    d = " ".join(f"{'M' if i == 0 else 'L'} {px:.1f} {py:.1f}" for i, (px, py) in enumerate(pts))
    return d, pts[-1]


def render_spark_table_svg(
    metrics: list[dict[str, Any]],
    title: str = "KPI Dashboard",
    theme: str = "light",
    width: int = 760,
) -> dict[str, Any]:
    """Render an accessible dark/light SVG metric table with sparklines and bullet bars."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    rows = _normalize_metrics(metrics)
    w = max(560, min(1400, int(width)))
    hdr_h = 30
    row_h = 44
    top = 56
    h = top + hdr_h + len(rows) * row_h + 18

    col_name = 20
    col_val = int(w * 0.30)
    col_delta = int(w * 0.44)
    col_spark = int(w * 0.59)
    spark_w = max(76, int(w * 0.16))
    col_bullet = col_spark + spark_w + 20
    bullet_w = max(70, w - col_bullet - 20)

    desc = f"KPI dashboard table with {len(rows)} metrics."
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="st-title st-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="st-title">{_esc(title)}</title>',
        f'<desc id="st-desc">{_esc(desc)}</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="34" fill="{th["text"]}" font-size="17" font-weight="700">{_esc(title)}</text>',
        f'<rect x="12" y="{top}" width="{w - 24}" height="{hdr_h}" rx="4" fill="{th["surface"]}"/>',
        f'<text x="{col_name}" y="{top + 19}" fill="{th["muted"]}" font-size="11" font-weight="600">METRIC</text>',
        f'<text x="{col_val}" y="{top + 19}" fill="{th["muted"]}" font-size="11" font-weight="600">CURRENT</text>',
        f'<text x="{col_delta}" y="{top + 19}" fill="{th["muted"]}" font-size="11" font-weight="600">DELTA</text>',
        f'<text x="{col_spark}" y="{top + 19}" fill="{th["muted"]}" font-size="11" font-weight="600">TREND</text>',
        f'<text x="{col_bullet}" y="{top + 19}" fill="{th["muted"]}" font-size="11" font-weight="600">TARGET</text>',
    ]

    for idx, r in enumerate(rows):
        ry = top + hdr_h + idx * row_h
        cy = ry + row_h / 2.0
        if idx % 2 == 1:
            parts.append(f'<rect x="12" y="{ry}" width="{w - 24}" height="{row_h}" fill="{th["row_alt"]}"/>')
        parts.append(f'<line x1="12" y1="{ry + row_h}" x2="{w - 12}" y2="{ry + row_h}" stroke="{th["border"]}" stroke-width="0.7"/>')
        parts.append(f'<text x="{col_name}" y="{cy + 4:.1f}" fill="{th["text"]}" font-size="12.5" font-weight="600">{_esc(r["name"])}</text>')
        parts.append(f'<text x="{col_val}" y="{cy + 4:.1f}" fill="{th["text"]}" font-size="12.5">{_esc(_fmt_num(r["current"], r["unit"]))}</text>')

        arrow = "▲" if r["direction"] == "up" else ("▼" if r["direction"] == "down" else "►")
        badge_fg = th["good"] if r["sentiment"] == "good" else (th["bad"] if r["sentiment"] == "bad" else th["flat"])
        badge_bg = th["good_bg"] if r["sentiment"] == "good" else (th["bad_bg"] if r["sentiment"] == "bad" else th["flat_bg"])
        delta_txt = f"{arrow} {r['delta_pct']:+.1f}%"
        parts.append(f'<rect x="{col_delta}" y="{cy - 10:.1f}" width="78" height="20" rx="10" fill="{badge_bg}"/>')
        parts.append(f'<text x="{col_delta + 39}" y="{cy + 3.5:.1f}" text-anchor="middle" fill="{badge_fg}" font-size="10.5" font-weight="600">{_esc(delta_txt)}</text>')

        s_d, (lx, ly) = _spark_path(r["history"], col_spark, cy - 11, spark_w, 22)
        s_col = badge_fg if r["sentiment"] != "neutral" else th["accent"]
        parts.append(f'<path d="{s_d}" fill="none" stroke="{s_col}" stroke-width="1.8" stroke-linejoin="round"><title>{_esc(r["name"])} trend</title></path>')
        parts.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="2.5" fill="{s_col}"/>')

        if r["target"] is not None:
            ref_max = max(r["current"], r["target"], 1e-9) * 1.15
            bw = max(2.0, min(bullet_w, (max(0.0, r["current"]) / ref_max) * bullet_w))
            tx = col_bullet + max(2.0, min(bullet_w, (max(0.0, r["target"]) / ref_max) * bullet_w))
            tip = f"Current {_fmt_num(r['current'], r['unit'])} / Target {_fmt_num(r['target'], r['unit'])}"
            parts.append(f'<rect x="{col_bullet}" y="{cy - 5:.1f}" width="{bullet_w}" height="10" rx="3" fill="{th["track"]}"><title>{_esc(tip)}</title></rect>')
            parts.append(f'<rect x="{col_bullet}" y="{cy - 5:.1f}" width="{bw:.1f}" height="10" rx="3" fill="{s_col}"/>')
            parts.append(f'<line x1="{tx:.1f}" y1="{cy - 9:.1f}" x2="{tx:.1f}" y2="{cy + 9:.1f}" stroke="{th["text"]}" stroke-width="2"/>')
        else:
            parts.append(f'<text x="{col_bullet}" y="{cy + 4:.1f}" fill="{th["muted"]}" font-size="11">—</text>')

    parts.append("</svg>")
    return {
        "row_count": len(rows),
        "width": w,
        "height": h,
        "theme": t_key,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def render_bullet_cards_svg(
    metrics: list[dict[str, Any]],
    title: str = "KPI Target Cards",
    theme: str = "light",
    columns: int = 2,
) -> dict[str, Any]:
    """Render horizontal KPI bullet-bar cards in a clean grid SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    rows = _normalize_metrics(metrics)
    cols = max(1, min(4, int(columns)))
    grid_rows = math.ceil(len(rows) / cols)
    card_w, card_h, gap = 240, 82, 16
    w = cols * card_w + (cols + 1) * gap
    h = 52 + grid_rows * card_h + (grid_rows + 1) * gap
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{_esc(title)}" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title>{_esc(title)}</title>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="{gap}" y="32" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]
    for idx, r in enumerate(rows):
        gr, gc = divmod(idx, cols)
        x = gap + gc * (card_w + gap)
        y = 48 + gr * (card_h + gap)
        col = th["good"] if r["sentiment"] == "good" else (th["bad"] if r["sentiment"] == "bad" else th["accent"])
        parts.append(f'<rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="8" fill="{th["surface"]}" stroke="{th["border"]}"/>')
        parts.append(f'<text x="{x + 14}" y="{y + 24}" fill="{th["muted"]}" font-size="11">{_esc(r["name"])}</text>')
        parts.append(f'<text x="{x + 14}" y="{y + 46}" fill="{th["text"]}" font-size="18" font-weight="700">{_esc(_fmt_num(r["current"], r["unit"]))}</text>')
        bw_max = card_w - 28
        ref = max(r["current"], r["target"] or r["current"], 1e-9) * 1.15
        bw = max(3.0, min(bw_max, (max(0.0, r["current"]) / ref) * bw_max))
        parts.append(f'<rect x="{x + 14}" y="{y + 58}" width="{bw_max}" height="10" rx="3" fill="{th["track"]}"/>')
        parts.append(f'<rect x="{x + 14}" y="{y + 58}" width="{bw:.1f}" height="10" rx="3" fill="{col}"/>')
        if r["target"] is not None:
            tx = x + 14 + max(2.0, min(bw_max, (max(0.0, r["target"]) / ref) * bw_max))
            parts.append(f'<line x1="{tx:.1f}" y1="{y + 54}" x2="{tx:.1f}" y2="{y + 72}" stroke="{th["text"]}" stroke-width="2"/>')
    parts.append("</svg>")
    return {"card_count": len(rows), "width": w, "height": h, "theme": t_key, "accessible": True, "svg": "\n".join(parts)}


def export_markdown_summary(metrics: list[dict[str, Any]]) -> dict[str, Any]:
    """Render a GFM Markdown KPI summary table."""
    rows = _normalize_metrics(metrics)
    lines = [
        "| Metric | Current | Delta | Target | Attainment |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        arrow = "▲" if r["direction"] == "up" else ("▼" if r["direction"] == "down" else "►")
        tgt = _fmt_num(r["target"], r["unit"]) if r["target"] is not None else "—"
        att = f"{r['attainment']:.1f}%" if r["attainment"] is not None else "—"
        lines.append(
            f"| {r['name']} | {_fmt_num(r['current'], r['unit'])} | {arrow} {r['delta_pct']:+.1f}% | {tgt} | {att} |"
        )
    return {"row_count": len(rows), "markdown": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_metric_summary":
            res = compute_metric_summary(payload["metrics"])
        elif name == "render_spark_table_svg":
            res = render_spark_table_svg(
                payload["metrics"],
                title=str(payload.get("title", "KPI Dashboard")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 760)),
            )
        elif name == "render_bullet_cards_svg":
            res = render_bullet_cards_svg(
                payload["metrics"],
                title=str(payload.get("title", "KPI Target Cards")),
                theme=str(payload.get("theme", "light")),
                columns=int(payload.get("columns", 2)),
            )
        elif name == "sort_metrics":
            res = sort_metrics(
                payload["metrics"],
                by=str(payload.get("by", "delta_pct")),
                descending=bool(payload.get("descending", True)),
            )
        elif name == "export_markdown_summary":
            res = export_markdown_summary(payload["metrics"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SVG dashboard spark table generator")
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
