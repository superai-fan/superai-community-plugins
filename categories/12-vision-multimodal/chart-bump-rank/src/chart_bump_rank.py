"""Pure-stdlib accessible ordinal rank-evolution bump chart SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-chart-bump-rank"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "text": "#0f172a",
        "muted": "#64748b",
        "dot_stroke": "#ffffff",
        "badge_bg": "#fef3c7",
        "badge_text": "#92400e",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d", "#dc2626"],
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "dot_stroke": "#0f172a",
        "badge_bg": "#451a03",
        "badge_text": "#fcd34d",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6", "#a3e635", "#f87171"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_ranks",
        "description": "Convert per-period numeric values into ordinal ranks (1 = best).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array"},
                "series": {"type": "object"},
                "descending": {"type": "boolean"},
                "tie_mode": {"type": "string", "enum": ["min", "dense"]},
            },
            "required": ["periods", "series"],
        },
    },
    {
        "name": "detect_rank_swaps",
        "description": "Detect consecutive-period rank overtakes, biggest climber, dropper, and volatility.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array"},
                "series": {"type": "object"},
                "descending": {"type": "boolean"},
            },
            "required": ["periods", "series"],
        },
    },
    {
        "name": "summarize_leader_streak",
        "description": "Compute longest #1 streak, top-K residency, and net start-to-end rank delta.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array"},
                "series": {"type": "object"},
                "top_k": {"type": "integer"},
                "descending": {"type": "boolean"},
            },
            "required": ["periods", "series"],
        },
    },
    {
        "name": "render_bump_svg",
        "description": "Render an accessible dark/light ordinal bump chart SVG with swap callouts and leader emphasis.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array"},
                "series": {"type": "object"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "descending": {"type": "boolean"},
                "show_swaps": {"type": "boolean"},
            },
            "required": ["periods", "series"],
        },
    },
    {
        "name": "export_rank_table",
        "description": "Export rank evolution matrix and Markdown summary table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array"},
                "series": {"type": "object"},
                "descending": {"type": "boolean"},
            },
            "required": ["periods", "series"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _validate_input(periods: list[Any], series: dict[str, Any]) -> tuple[list[str], dict[str, list[float]]]:
    if not isinstance(periods, list) or len(periods) < 2:
        raise ValueError("periods must be a list with at least 2 labels")
    if not isinstance(series, dict) or len(series) < 2:
        raise ValueError("series must be an object with at least 2 entities")
    norm_p = [str(p).strip() or f"P{i + 1}" for i, p in enumerate(periods)]
    norm_s: dict[str, list[float]] = {}
    for name, vals in series.items():
        key = str(name).strip()
        if not key:
            raise ValueError("series entity name cannot be empty")
        if not isinstance(vals, list) or len(vals) != len(norm_p):
            raise ValueError(f"series[{key!r}] must have exactly {len(norm_p)} values")
        norm_s[key] = [float(v) for v in vals]
    return norm_p, norm_s


def compute_ranks(
    periods: list[Any],
    series: dict[str, Any],
    descending: bool = True,
    tie_mode: str = "min",
) -> dict[str, Any]:
    """Convert raw per-period values into ordinal ranks (1 = best)."""
    norm_p, norm_s = _validate_input(periods, series)
    if tie_mode not in {"min", "dense"}:
        raise ValueError("tie_mode must be 'min' or 'dense'")
    names = sorted(norm_s.keys())
    ranks: dict[str, list[int]] = {n: [] for n in names}

    for pi in range(len(norm_p)):
        pairs = [(norm_s[n][pi], n) for n in names]
        pairs.sort(key=lambda item: (-item[0] if descending else item[0], item[1]))
        prev_val: float | None = None
        cur_rank = 0
        for idx, (val, name) in enumerate(pairs):
            if prev_val is None or val != prev_val:
                cur_rank = (cur_rank + 1) if tie_mode == "dense" else (idx + 1)
                prev_val = val
            ranks[name].append(cur_rank)

    max_rank = max(r for rs in ranks.values() for r in rs)
    return {
        "periods": norm_p,
        "entities": names,
        "entity_count": len(names),
        "max_rank": max_rank,
        "descending": bool(descending),
        "ranks": ranks,
        "values": norm_s,
    }


def detect_rank_swaps(
    periods: list[Any],
    series: dict[str, Any],
    descending: bool = True,
) -> dict[str, Any]:
    """Identify consecutive-period overtakes, climbers, droppers, and volatility."""
    data = compute_ranks(periods, series, descending=descending)
    norm_p = data["periods"]
    names = data["entities"]
    ranks = data["ranks"]

    swaps: list[dict[str, Any]] = []
    for pi in range(len(norm_p) - 1):
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                a, b = names[i], names[j]
                ra0, ra1 = ranks[a][pi], ranks[a][pi + 1]
                rb0, rb1 = ranks[b][pi], ranks[b][pi + 1]
                if ra0 > rb0 and ra1 < rb1:
                    swaps.append({"from_period": norm_p[pi], "to_period": norm_p[pi + 1], "period_index": pi + 1, "overtaker": a, "overtaken": b, "new_rank": ra1})
                elif rb0 > ra0 and rb1 < ra1:
                    swaps.append({"from_period": norm_p[pi], "to_period": norm_p[pi + 1], "period_index": pi + 1, "overtaker": b, "overtaken": a, "new_rank": rb1})

    net_deltas = {n: ranks[n][0] - ranks[n][-1] for n in names}  # positive = improved
    volatility = {
        n: sum(abs(ranks[n][k + 1] - ranks[n][k]) for k in range(len(norm_p) - 1))
        for n in names
    }
    climber = max(names, key=lambda n: (net_deltas[n], -ranks[n][-1]))
    dropper = min(names, key=lambda n: (net_deltas[n], -ranks[n][-1]))
    return {
        "swap_count": len(swaps),
        "swaps": swaps,
        "net_deltas": net_deltas,
        "volatility": volatility,
        "biggest_climber": climber,
        "biggest_dropper": dropper,
    }


def summarize_leader_streak(
    periods: list[Any],
    series: dict[str, Any],
    top_k: int = 3,
    descending: bool = True,
) -> dict[str, Any]:
    """Compute longest #1 streak, top-K residency, and final leader."""
    data = compute_ranks(periods, series, descending=descending)
    names = data["entities"]
    ranks = data["ranks"]
    k = max(1, min(len(names), int(top_k)))

    summary: dict[str, dict[str, Any]] = {}
    for n in names:
        rs = ranks[n]
        cur_streak = 0
        best_streak = 0
        for r in rs:
            if r == 1:
                cur_streak += 1
                best_streak = max(best_streak, cur_streak)
            else:
                cur_streak = 0
        summary[n] = {
            "start_rank": rs[0],
            "end_rank": rs[-1],
            "delta": rs[0] - rs[-1],
            "periods_at_1": sum(1 for r in rs if r == 1),
            "longest_streak_at_1": best_streak,
            "periods_in_top_k": sum(1 for r in rs if r <= k),
            "avg_rank": round(sum(rs) / len(rs), 2),
        }
    final_leaders = [n for n in names if ranks[n][-1] == 1]
    longest_holder = max(names, key=lambda n: (summary[n]["longest_streak_at_1"], -summary[n]["avg_rank"]))
    return {"top_k": k, "final_leaders": final_leaders, "longest_streak_holder": longest_holder, "entities": summary}


def export_rank_table(
    periods: list[Any],
    series: dict[str, Any],
    descending: bool = True,
) -> dict[str, Any]:
    """Export rank evolution matrix and Markdown table."""
    data = compute_ranks(periods, series, descending=descending)
    norm_p = data["periods"]
    ranks = data["ranks"]
    ordered = sorted(data["entities"], key=lambda n: (ranks[n][-1], n))
    header = "| Entity | " + " | ".join(norm_p) + " | Delta |"
    sep = "| --- | " + " | ".join("---:" for _ in norm_p) + " | ---: |"
    rows_md = [header, sep]
    matrix = []
    for n in ordered:
        rs = ranks[n]
        delta = rs[0] - rs[-1]
        d_str = f"+{delta}" if delta > 0 else str(delta)
        rows_md.append(f"| {n} | " + " | ".join(f"#{r}" for r in rs) + f" | {d_str} |")
        matrix.append({"entity": n, "ranks": rs, "delta": delta})
    return {"periods": norm_p, "rows": matrix, "markdown": "\n".join(rows_md)}


def render_bump_svg(
    periods: list[Any],
    series: dict[str, Any],
    title: str = "Rank Evolution",
    theme: str = "light",
    width: int = 720,
    height: int = 420,
    descending: bool = True,
    show_swaps: bool = True,
) -> dict[str, Any]:
    """Render an accessible dark/light ordinal bump chart SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    data = compute_ranks(periods, series, descending=descending)
    swap_info = detect_rank_swaps(periods, series, descending=descending)
    norm_p = data["periods"]
    names = data["entities"]
    ranks = data["ranks"]
    vals = data["values"]
    max_r = max(2, data["max_rank"])
    w, h = max(420, int(width)), max(280, int(height))
    left, right, top, bottom = 104.0, 108.0, 66.0, 48.0
    plot_w = w - left - right
    plot_h = h - top - bottom
    step_x = plot_w / max(1, len(norm_p) - 1)
    step_y = plot_h / max(1, max_r - 1)

    def pt_xy(pi: int, rank: int) -> tuple[float, float]:
        return left + pi * step_x, top + (rank - 1) * step_y

    color_map = {n: th["palette"][i % len(th["palette"])] for i, n in enumerate(names)}
    final_leaders = {n for n in names if ranks[n][-1] == 1}

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="bm-title bm-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="bm-title">{_esc(title)}</title>',
        f'<desc id="bm-desc">Bump chart tracking {len(names)} entities across {len(norm_p)} periods with {swap_info["swap_count"]} rank swaps.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{len(names)} entities | {len(norm_p)} periods | {swap_info["swap_count"]} rank swaps</text>',
    ]

    # Period vertical guides and headers
    for pi, p_lbl in enumerate(norm_p):
        px = left + pi * step_x
        parts.append(f'<line x1="{px:.1f}" y1="{top - 8:.1f}" x2="{px:.1f}" y2="{top + plot_h + 8:.1f}" stroke="{th["grid"]}" stroke-width="1" stroke-dasharray="3 3"/>')
        parts.append(f'<text x="{px:.1f}" y="{h - 18:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="10.5" font-weight="600">{_esc(p_lbl)}</text>')

    # Smooth cubic Bezier trajectories (leader rendered last on top with bolder stroke)
    ordered = sorted(names, key=lambda n: 1 if n in final_leaders else 0)
    for n in ordered:
        col = color_map[n]
        is_leader = n in final_leaders
        sw = "4.0" if is_leader else "2.4"
        opacity = "1.0" if is_leader else "0.82"
        coords = [pt_xy(pi, ranks[n][pi]) for pi in range(len(norm_p))]
        d_parts = [f"M{coords[0][0]:.1f} {coords[0][1]:.1f}"]
        for k in range(len(coords) - 1):
            x0, y0 = coords[k]
            x1, y1 = coords[k + 1]
            cx = (x0 + x1) * 0.5
            d_parts.append(f"C{cx:.1f} {y0:.1f} {cx:.1f} {y1:.1f} {x1:.1f} {y1:.1f}")
        parts.append(
            f'<path d="{" ".join(d_parts)}" fill="none" stroke="{col}" stroke-width="{sw}" '
            f'stroke-opacity="{opacity}" stroke-linecap="round"><title>{_esc(n)}: #{ranks[n][0]} -> #{ranks[n][-1]}</title></path>'
        )
        for pi, (x, y) in enumerate(coords):
            r = 5.5 if is_leader else 4.2
            tip = f"{n} @ {norm_p[pi]}: rank #{ranks[n][pi]} (value {vals[n][pi]})"
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{col}" stroke="{th["dot_stroke"]}" stroke-width="1.5"><title>{_esc(tip)}</title></circle>')
        # Start & end labels
        sx, sy = coords[0]
        ex, ey = coords[-1]
        fw = "700" if is_leader else "500"
        parts.append(f'<text x="{sx - 10:.1f}" y="{sy + 3.5:.1f}" text-anchor="end" fill="{th["text"]}" font-size="10.5" font-weight="{fw}">{_esc(n)} #{ranks[n][0]}</text>')
        parts.append(f'<text x="{ex + 10:.1f}" y="{ey + 3.5:.1f}" text-anchor="start" fill="{col}" font-size="10.5" font-weight="{fw}">#{ranks[n][-1]} {_esc(n)}</text>')

    # Optional swap callout pills on the first few overtakes
    if show_swaps:
        seen_slots: set[int] = set()
        for sw_item in swap_info["swaps"][:4]:
            pi = sw_item["period_index"]
            if pi in seen_slots:
                continue
            seen_slots.add(pi)
            cx, cy = pt_xy(pi, sw_item["new_rank"])
            label = f"▲ {sw_item['overtaker']}"
            pill_w = max(56.0, len(label) * 6.4 + 12.0)
            py = max(top - 22.0, cy - 22.0)
            parts.append(f'<rect x="{cx - pill_w / 2:.1f}" y="{py:.1f}" width="{pill_w:.1f}" height="15" rx="7" fill="{th["badge_bg"]}"/>')
            parts.append(f'<text x="{cx:.1f}" y="{py + 10.5:.1f}" text-anchor="middle" fill="{th["badge_text"]}" font-size="8.5" font-weight="600">{_esc(label)}</text>')

    parts.append("</svg>")
    return {
        "entity_count": len(names),
        "period_count": len(norm_p),
        "swap_count": swap_info["swap_count"],
        "final_leaders": sorted(final_leaders),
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
        if name == "compute_ranks":
            res = compute_ranks(
                payload["periods"], payload["series"],
                descending=bool(payload.get("descending", True)),
                tie_mode=str(payload.get("tie_mode", "min")),
            )
        elif name == "detect_rank_swaps":
            res = detect_rank_swaps(
                payload["periods"], payload["series"],
                descending=bool(payload.get("descending", True)),
            )
        elif name == "summarize_leader_streak":
            res = summarize_leader_streak(
                payload["periods"], payload["series"],
                top_k=int(payload.get("top_k", 3)),
                descending=bool(payload.get("descending", True)),
            )
        elif name == "render_bump_svg":
            res = render_bump_svg(
                payload["periods"], payload["series"],
                title=str(payload.get("title", "Rank Evolution")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 720)), height=int(payload.get("height", 420)),
                descending=bool(payload.get("descending", True)),
                show_swaps=bool(payload.get("show_swaps", True)),
            )
        elif name == "export_rank_table":
            res = export_rank_table(
                payload["periods"], payload["series"],
                descending=bool(payload.get("descending", True)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Ordinal bump rank chart SVG generator")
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
