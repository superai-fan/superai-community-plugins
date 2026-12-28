"""Pure-stdlib multi-metric executive spark-panel SVG generator with SLA red-zones."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-svg-horizon-grid"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "header_bg": "#f1f5f9",
        "card": "#f8fafc",
        "border": "#e2e8f0",
        "line": "#2563eb",
        "redzone": "#dc2626",
        "ok": "#059669",
        "ok_bg": "#d1fae5",
        "warn": "#d97706",
        "warn_bg": "#fef3c7",
        "breach": "#dc2626",
        "breach_bg": "#fee2e2",
        "text": "#0f172a",
        "muted": "#64748b",
    },
    "dark": {
        "bg": "#0f172a",
        "header_bg": "#1e293b",
        "card": "#1e293b",
        "border": "#334155",
        "line": "#60a5fa",
        "redzone": "#f87171",
        "ok": "#34d399",
        "ok_bg": "#064e3b",
        "warn": "#fbbf24",
        "warn_bg": "#451a03",
        "breach": "#f87171",
        "breach_bg": "#450a0a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_sla_panels",
        "description": "Evaluate metrics against optional SLA limits and z-score anomaly thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "panels": {"type": "array"},
                "z_threshold": {"type": "number"},
            },
            "required": ["panels"],
        },
    },
    {
        "name": "find_breached_panels",
        "description": "Return breaching or warning panels ranked by severity and red-zone share.",
        "inputSchema": {
            "type": "object",
            "properties": {"panels": {"type": "array"}},
            "required": ["panels"],
        },
    },
    {
        "name": "summarize_exec_health",
        "description": "Compute executive green/amber/red status counts and overall 0-100 health score.",
        "inputSchema": {
            "type": "object",
            "properties": {"panels": {"type": "array"}},
            "required": ["panels"],
        },
    },
    {
        "name": "render_spark_panel_svg",
        "description": "Render an accessible dark/light executive spark-panel SVG with SLA red-zone bands.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "panels": {"type": "array"},
                "cols": {"type": "integer"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "z_threshold": {"type": "number"},
            },
            "required": ["panels"],
        },
    },
    {
        "name": "export_panel_markdown",
        "description": "Export executive SLA panel statuses as Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {"panels": {"type": "array"}},
            "required": ["panels"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.1f}".rstrip("0").rstrip(".") or "0"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def evaluate_sla_panels(panels: list[Any], z_threshold: float = 1.8) -> dict[str, Any]:
    """Evaluate metric panels against SLA thresholds and detect z-score anomalies."""
    if not isinstance(panels, list) or not panels:
        raise ValueError("panels must be a non-empty list of metric panel objects")
    zt = max(0.5, float(z_threshold))
    results = []
    for idx, raw in enumerate(panels):
        if not isinstance(raw, dict):
            raise ValueError(f"panels[{idx}] must be an object")
        name = str(raw.get("name") or f"Metric {idx + 1}").strip()
        vals = raw.get("values")
        if not isinstance(vals, list) or len(vals) < 2:
            raise ValueError(f"Panel {name!r} values must contain at least 2 numbers")
        nums = [float(v) for v in vals]
        if not all(math.isfinite(x) for x in nums):
            raise ValueError(f"Panel {name!r} contains non-finite values")
        sla = float(raw["sla_limit"]) if raw.get("sla_limit") is not None else None
        breach_above = bool(raw.get("breach_above", True))
        unit = str(raw.get("unit") or "").strip()

        mean = sum(nums) / len(nums)
        sd = statistics.pstdev(nums)
        anoms = [i for i, v in enumerate(nums) if sd > 1e-12 and abs((v - mean) / sd) >= zt]
        red_idxs: list[int] = []
        if sla is not None:
            red_idxs = [i for i, v in enumerate(nums) if (v > sla if breach_above else v < sla)]
        red_pct = (len(red_idxs) / len(nums)) * 100.0
        last_bad = (len(nums) - 1) in red_idxs
        if last_bad:
            status = "breach"
        elif red_idxs or anoms:
            status = "warn"
        else:
            status = "ok"

        results.append({
            "name": name,
            "unit": unit,
            "values": nums,
            "last": round(nums[-1], 4),
            "min": round(min(nums), 4),
            "max": round(max(nums), 4),
            "mean": round(mean, 4),
            "sla_limit": sla,
            "breach_above": breach_above,
            "redzone_indices": red_idxs,
            "redzone_pct": round(red_pct, 2),
            "anomaly_indices": anoms,
            "anomaly_count": len(anoms),
            "status": status,
        })
    return {"panel_count": len(results), "z_threshold": zt, "panels": results}


def find_breached_panels(panels: list[Any]) -> dict[str, Any]:
    """Return panels in breach or warn state ranked by severity."""
    ev = evaluate_sla_panels(panels)["panels"]
    sev_rank = {"breach": 2, "warn": 1, "ok": 0}
    flagged = [p for p in ev if p["status"] != "ok"]
    flagged.sort(key=lambda p: (-sev_rank[p["status"]], -p["redzone_pct"], -p["anomaly_count"], p["name"]))
    return {
        "flagged_count": len(flagged),
        "panels": [
            {"name": p["name"], "status": p["status"], "last": p["last"], "redzone_pct": p["redzone_pct"], "anomaly_count": p["anomaly_count"]}
            for p in flagged
        ],
    }


def summarize_exec_health(panels: list[Any]) -> dict[str, Any]:
    """Compute fleet ok/warn/breach counts and 0-100 executive health score."""
    ev = evaluate_sla_panels(panels)["panels"]
    n = len(ev)
    ok_c = sum(1 for p in ev if p["status"] == "ok")
    warn_c = sum(1 for p in ev if p["status"] == "warn")
    breach_c = sum(1 for p in ev if p["status"] == "breach")
    score = round(((ok_c * 100.0) + (warn_c * 65.0)) / n, 1)
    worst = sorted(ev, key=lambda p: (0 if p["status"] == "breach" else (1 if p["status"] == "warn" else 2), -p["redzone_pct"]))[0]["name"]
    return {
        "panel_count": n,
        "ok_count": ok_c,
        "warn_count": warn_c,
        "breach_count": breach_c,
        "health_score": score,
        "top_attention": worst if (warn_c or breach_c) else None,
    }


def export_panel_markdown(panels: list[Any]) -> dict[str, Any]:
    """Export panel statuses as a Markdown table."""
    ev = evaluate_sla_panels(panels)["panels"]
    md = ["| Panel | Last | SLA | Red Zone | Anomalies | Status |", "| --- | ---: | ---: | ---: | ---: | --- |"]
    for p in ev:
        sla_s = _fmt_num(p["sla_limit"]) if p["sla_limit"] is not None else "-"
        md.append(f"| {p['name']} | {_fmt_num(p['last'])}{p['unit']} | {sla_s} | {p['redzone_pct']:.0f}% | {p['anomaly_count']} | {p['status']} |")
    return {"panel_count": len(ev), "markdown": "\n".join(md)}


def render_spark_panel_svg(
    panels: list[Any],
    cols: int = 3,
    title: str = "Executive SLA Spark Panels",
    theme: str = "light",
    width: int = 780,
    z_threshold: float = 1.8,
) -> dict[str, Any]:
    """Render an accessible dark/light executive spark-panel grid SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    ev = evaluate_sla_panels(panels, z_threshold=z_threshold)["panels"]
    health = summarize_exec_health(panels)

    n = len(ev)
    n_cols = max(1, min(4, min(int(cols), n)))
    n_rows = math.ceil(n / n_cols)
    w = max(480, int(width))
    pad_x, header_h, gap, bot = 20.0, 80.0, 14.0, 20.0
    card_w = (w - pad_x * 2 - gap * (n_cols - 1)) / n_cols
    card_h = 122.0
    h = int(header_h + 14.0 + n_rows * card_h + max(0, n_rows - 1) * gap + bot)

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="hg-title hg-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="hg-title">{_esc(title)}</title>',
        f'<desc id="hg-desc">Executive dashboard: {n} panels, health score {health["health_score"]}/100 ({health["ok_count"]} ok, {health["warn_count"]} warn, {health["breach_count"]} breach).</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<rect x="0" y="0" width="{w}" height="{header_h:.1f}" fill="{th["header_bg"]}"/>',
        f'<text x="20" y="32" fill="{th["text"]}" font-size="17" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="54" fill="{th["muted"]}" font-size="10.5">Health Score: {health["health_score"]:.1f}/100 | OK: {health["ok_count"]} | Warn: {health["warn_count"]} | Breach: {health["breach_count"]}</text>',
    ]

    # Top-right executive health pill
    h_col = th["ok"] if health["health_score"] >= 85 else (th["warn"] if health["health_score"] >= 60 else th["breach"])
    h_bg = th["ok_bg"] if health["health_score"] >= 85 else (th["warn_bg"] if health["health_score"] >= 60 else th["breach_bg"])
    parts.append(f'<rect x="{w - 118:.1f}" y="20" width="98" height="34" rx="17" fill="{h_bg}" stroke="{h_col}" stroke-width="1.2"/>')
    parts.append(f'<text x="{w - 69:.1f}" y="42" text-anchor="middle" fill="{h_col}" font-size="14" font-weight="700">{health["health_score"]:.0f} / 100</text>')

    top_grid = header_h + 14.0
    for idx, p in enumerate(ev):
        ri, ci = idx // n_cols, idx % n_cols
        cx0 = pad_x + ci * (card_w + gap)
        cy0 = top_grid + ri * (card_h + gap)
        s_col = th[p["status"]]
        s_bg = th[f"{p['status']}_bg"]

        ys = list(p["values"])
        if p["sla_limit"] is not None:
            ys.append(p["sla_limit"])
        y_lo, y_hi = min(ys), max(ys)
        span = max(1e-6, y_hi - y_lo)
        y_lo -= span * 0.1
        y_hi += span * 0.1

        px0, px1 = cx0 + 12.0, cx0 + card_w - 12.0
        py0, py1 = cy0 + 46.0, cy0 + card_h - 14.0
        pw, ph = px1 - px0, py1 - py0

        def map_pt(i: int, v: float) -> tuple[float, float]:
            return px0 + (i / max(1, len(p["values"]) - 1)) * pw, py1 - ((v - y_lo) / (y_hi - y_lo)) * ph

        lbl = p["name"] if len(p["name"]) <= 16 else p["name"][:15] + "…"
        tip = f"{p['name']}: last={_fmt_num(p['last'])}{p['unit']}, status={p['status']}, redzone={p['redzone_pct']:.0f}%"
        parts.append(f'<g><title>{_esc(tip)}</title>')
        parts.append(f'<rect x="{cx0:.1f}" y="{cy0:.1f}" width="{card_w:.1f}" height="{card_h:.1f}" rx="8" fill="{th["card"]}" stroke="{th["border"]}" stroke-width="1"/>')
        parts.append(f'<text x="{cx0 + 12:.1f}" y="{cy0 + 20:.1f}" fill="{th["text"]}" font-size="10.5" font-weight="600">{_esc(lbl)}</text>')
        parts.append(f'<rect x="{cx0 + card_w - 58:.1f}" y="{cy0 + 8:.1f}" width="46" height="16" rx="8" fill="{s_bg}"/>')
        parts.append(f'<text x="{cx0 + card_w - 35:.1f}" y="{cy0 + 19.5:.1f}" text-anchor="middle" fill="{s_col}" font-size="8.5" font-weight="700">{p["status"].upper()}</text>')
        parts.append(f'<text x="{cx0 + 12:.1f}" y="{cy0 + 38:.1f}" fill="{th["text"]}" font-size="14" font-weight="700">{_fmt_num(p["last"])}{_esc(p["unit"])}</text>')

        # SLA red-zone shaded band
        if p["sla_limit"] is not None:
            sy = map_pt(0, p["sla_limit"])[1]
            if p["breach_above"]:
                parts.append(f'<rect x="{px0:.1f}" y="{py0:.1f}" width="{pw:.1f}" height="{max(0.0, sy - py0):.1f}" fill="{th["redzone"]}" fill-opacity="0.14"/>')
            else:
                parts.append(f'<rect x="{px0:.1f}" y="{sy:.1f}" width="{pw:.1f}" height="{max(0.0, py1 - sy):.1f}" fill="{th["redzone"]}" fill-opacity="0.14"/>')
            parts.append(f'<line x1="{px0:.1f}" y1="{sy:.1f}" x2="{px1:.1f}" y2="{sy:.1f}" stroke="{th["redzone"]}" stroke-width="1" stroke-dasharray="4 3"/>')

        coords = [map_pt(i, v) for i, v in enumerate(p["values"])]
        pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
        parts.append(f'<polyline points="{pts_str}" fill="none" stroke="{th["line"]}" stroke-width="2.0" stroke-linejoin="round"/>')
        for ai in p["anomaly_indices"]:
            ax, ay = coords[ai]
            parts.append(f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="3.6" fill="{th["warn"]}"/>')
        for ri_idx in p["redzone_indices"]:
            rx, ry = coords[ri_idx]
            parts.append(f'<circle cx="{rx:.1f}" cy="{ry:.1f}" r="3.2" fill="{th["breach"]}"/>')
        parts.append("</g>")

    parts.append("</svg>")
    return {
        "panel_count": n,
        "health_score": health["health_score"],
        "breach_count": health["breach_count"],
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
        if name == "evaluate_sla_panels":
            res = evaluate_sla_panels(payload["panels"], z_threshold=float(payload.get("z_threshold", 1.8)))
        elif name == "find_breached_panels":
            res = find_breached_panels(payload["panels"])
        elif name == "summarize_exec_health":
            res = summarize_exec_health(payload["panels"])
        elif name == "render_spark_panel_svg":
            res = render_spark_panel_svg(
                payload["panels"],
                cols=int(payload.get("cols", 3)),
                title=str(payload.get("title", "Executive SLA Spark Panels")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 780)),
                z_threshold=float(payload.get("z_threshold", 1.8)),
            )
        elif name == "export_panel_markdown":
            res = export_panel_markdown(payload["panels"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Executive spark-panel SLA SVG generator")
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
