"""Pure-stdlib multi-stage categorical alluvial flow diagram SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-alluvial-flow"
_SVG_NS = "http://www.w3.org/2000/svg"
_DROP_WORDS = ("drop", "churn", "lost", "exit", "bounce", "fail", "cancel")

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "drop": "#dc2626",
        "badge_bg": "#fee2e2",
        "badge_text": "#991b1b",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d"],
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "drop": "#f87171",
        "badge_bg": "#450a0a",
        "badge_text": "#fca5a5",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6", "#a3e635"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_alluvial_layout",
        "description": "Compute 3+ stage column nodes, sorted vertical stacks, and transition ribbon totals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stages": {"type": "array"},
                "flows": {"type": "array"},
            },
            "required": ["stages", "flows"],
        },
    },
    {
        "name": "compute_dropoff_metrics",
        "description": "Compute stage-to-stage retention %, drop-off volumes, and largest leak transition.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stages": {"type": "array"},
                "flows": {"type": "array"},
                "drop_labels": {"type": "array"},
            },
            "required": ["stages", "flows"],
        },
    },
    {
        "name": "trace_cohort_paths",
        "description": "Return top-K full multi-stage pathways ranked by flow volume and share %.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stages": {"type": "array"},
                "flows": {"type": "array"},
                "top_k": {"type": "integer"},
            },
            "required": ["stages", "flows"],
        },
    },
    {
        "name": "render_alluvial_svg",
        "description": "Render an accessible dark/light multi-stage alluvial flow SVG with drop-off callouts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stages": {"type": "array"},
                "flows": {"type": "array"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "drop_labels": {"type": "array"},
            },
            "required": ["stages", "flows"],
        },
    },
    {
        "name": "export_alluvial_markdown",
        "description": "Export top pathways and transition totals as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stages": {"type": "array"},
                "flows": {"type": "array"},
                "top_k": {"type": "integer"},
            },
            "required": ["stages", "flows"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.0f}"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _is_drop_label(label: str, custom: set[str] | None = None) -> bool:
    low = label.strip().lower()
    if custom and low in custom:
        return True
    return any(tok in low for tok in _DROP_WORDS)


def _normalize(stages: list[Any], flows: list[Any]) -> tuple[list[str], list[dict[str, Any]]]:
    if not isinstance(stages, list) or len(stages) < 2:
        raise ValueError("stages must contain at least 2 column names")
    if not isinstance(flows, list) or not flows:
        raise ValueError("flows must be a non-empty list of path records")
    st_names = [str(s).strip() or f"S{i + 1}" for i, s in enumerate(stages)]
    n_st = len(st_names)
    norm_f: list[dict[str, Any]] = []
    for idx, raw in enumerate(flows):
        if isinstance(raw, dict) and "path" in raw and "value" in raw:
            path = [str(p).strip() for p in raw["path"]]
            val = float(raw["value"])
        elif isinstance(raw, (list, tuple)) and len(raw) == 2 and isinstance(raw[0], (list, tuple)):
            path = [str(p).strip() for p in raw[0]]
            val = float(raw[1])
        else:
            raise ValueError(f"flows[{idx}] must be {{'path': [...], 'value': num}}")
        if len(path) != n_st or any(not p for p in path):
            raise ValueError(f"flows[{idx}].path must contain exactly {n_st} non-empty labels")
        if not math.isfinite(val) or val <= 0:
            raise ValueError(f"flows[{idx}].value must be positive and finite")
        norm_f.append({"path": path, "value": val})
    return st_names, norm_f


def build_alluvial_layout(stages: list[Any], flows: list[Any]) -> dict[str, Any]:
    """Build multi-stage column nodes and sorted transition ribbon aggregates."""
    st_names, norm_f = _normalize(stages, flows)
    n_st = len(st_names)
    total_flow = sum(f["value"] for f in norm_f)

    # Aggregate node totals per stage
    columns: list[list[dict[str, Any]]] = []
    for si in range(n_st):
        agg: dict[str, float] = {}
        for f in norm_f:
            lbl = f["path"][si]
            agg[lbl] = agg.get(lbl, 0.0) + f["value"]
        ordered = sorted(agg.items(), key=lambda kv: (-kv[1], kv[0]))
        columns.append([
            {"stage": si, "label": lbl, "value": round(val, 4), "share_pct": round((val / total_flow) * 100.0, 2)}
            for lbl, val in ordered
        ])

    # Aggregate adjacent stage transitions
    ribbons: list[dict[str, Any]] = []
    for si in range(n_st - 1):
        t_agg: dict[tuple[str, str], float] = {}
        for f in norm_f:
            key = (f["path"][si], f["path"][si + 1])
            t_agg[key] = t_agg.get(key, 0.0) + f["value"]
        for (src, dst), val in sorted(t_agg.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1])):
            ribbons.append({
                "from_stage": si,
                "to_stage": si + 1,
                "source": src,
                "target": dst,
                "value": round(val, 4),
                "share_pct": round((val / total_flow) * 100.0, 2),
            })

    return {
        "stage_count": n_st,
        "stages": st_names,
        "total_flow": round(total_flow, 4),
        "columns": columns,
        "ribbons": ribbons,
    }


def compute_dropoff_metrics(
    stages: list[Any],
    flows: list[Any],
    drop_labels: list[str] | None = None,
) -> dict[str, Any]:
    """Compute stage-to-stage retention %, drop-off volumes, and top leak."""
    custom = {str(x).strip().lower() for x in (drop_labels or [])}
    layout = build_alluvial_layout(stages, flows)
    total = layout["total_flow"]
    stage_stats = []
    for si, col in enumerate(layout["columns"]):
        drop_val = sum(n["value"] for n in col if _is_drop_label(n["label"], custom))
        retained = max(0.0, total - drop_val)
        stage_stats.append({
            "stage": layout["stages"][si],
            "retained": round(retained, 4),
            "dropped": round(drop_val, 4),
            "retention_pct": round((retained / total) * 100.0, 2) if total else 0.0,
            "dropoff_pct": round((drop_val / total) * 100.0, 2) if total else 0.0,
        })

    drop_ribbons = [r for r in layout["ribbons"] if _is_drop_label(r["target"], custom) and not _is_drop_label(r["source"], custom)]
    top_leak = max(drop_ribbons, key=lambda r: r["value"]) if drop_ribbons else None
    return {
        "total_flow": total,
        "end_retention_pct": stage_stats[-1]["retention_pct"],
        "stage_stats": stage_stats,
        "top_leak": top_leak,
    }


def trace_cohort_paths(stages: list[Any], flows: list[Any], top_k: int = 5) -> dict[str, Any]:
    """Return top-K full multi-stage pathways ranked by volume."""
    st_names, norm_f = _normalize(stages, flows)
    total = sum(f["value"] for f in norm_f)
    merged: dict[tuple[str, ...], float] = {}
    for f in norm_f:
        key = tuple(f["path"])
        merged[key] = merged.get(key, 0.0) + f["value"]
    ranked = sorted(merged.items(), key=lambda kv: (-kv[1], kv[0]))
    k = max(1, min(len(ranked), int(top_k)))
    return {
        "stages": st_names,
        "total_flow": round(total, 4),
        "unique_paths": len(ranked),
        "paths": [
            {"path": list(p), "label": " -> ".join(p), "value": round(v, 4), "share_pct": round((v / total) * 100.0, 2)}
            for p, v in ranked[:k]
        ],
    }


def export_alluvial_markdown(stages: list[Any], flows: list[Any], top_k: int = 6) -> dict[str, Any]:
    """Export top pathways as Markdown table."""
    tr = trace_cohort_paths(stages, flows, top_k=top_k)
    md = ["| Pathway | Volume | Share |", "| --- | ---: | ---: |"]
    for p in tr["paths"]:
        md.append(f"| {p['label']} | {_fmt_num(p['value'])} | {p['share_pct']:.2f}% |")
    return {"total_flow": tr["total_flow"], "markdown": "\n".join(md)}


def render_alluvial_svg(
    stages: list[Any],
    flows: list[Any],
    title: str = "Alluvial Flow Diagram",
    theme: str = "light",
    width: int = 780,
    height: int = 440,
    drop_labels: list[str] | None = None,
) -> dict[str, Any]:
    """Render an accessible dark/light multi-stage alluvial flow diagram SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    custom_drop = {str(x).strip().lower() for x in (drop_labels or [])}
    layout = build_alluvial_layout(stages, flows)
    drop_info = compute_dropoff_metrics(stages, flows, drop_labels=drop_labels)

    w, h = max(480, int(width)), max(300, int(height))
    left, right, top, bottom = 36.0, 36.0, 74.0, 32.0
    node_w = 18.0
    col_gap = 12.0
    plot_h = h - top - bottom
    n_st = layout["stage_count"]
    total = layout["total_flow"] or 1.0
    step_x = (w - left - right - node_w) / max(1, n_st - 1)

    max_nodes = max(len(c) for c in layout["columns"])
    usable_h = max(80.0, plot_h - max(0, max_nodes - 1) * col_gap)
    scale = usable_h / total

    # Assign vertical rectangles for every node
    node_pos: dict[tuple[int, str], dict[str, float]] = {}
    node_color: dict[tuple[int, str], str] = {}
    src_offset: dict[tuple[int, str], float] = {}
    dst_offset: dict[tuple[int, str], float] = {}

    for si, col in enumerate(layout["columns"]):
        x = left + si * step_x
        col_h = sum(n["value"] * scale for n in col) + max(0, len(col) - 1) * col_gap
        y = top + (plot_h - col_h) * 0.5
        for ni, n in enumerate(col):
            nh = max(4.0, n["value"] * scale)
            key = (si, n["label"])
            node_pos[key] = {"x": x, "y": y, "h": nh, "val": n["value"]}
            node_color[key] = th["drop"] if _is_drop_label(n["label"], custom_drop) else th["palette"][ni % len(th["palette"])]
            src_offset[key] = y
            dst_offset[key] = y
            y += nh + col_gap

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="al-title al-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="al-title">{_esc(title)}</title>',
        f'<desc id="al-desc">Alluvial diagram across {n_st} stages totaling {total:g}; final retention {drop_info["end_retention_pct"]}%.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">total: {_fmt_num(total)} | {n_st} stages | end retention: {drop_info["end_retention_pct"]:.1f}%</text>',
    ]

    # Stage headers
    for si, st_lbl in enumerate(layout["stages"]):
        cx = left + si * step_x + node_w * 0.5
        anchor = "start" if si == 0 else ("end" if si == n_st - 1 else "middle")
        tx = (left if si == 0 else (left + si * step_x + node_w if si == n_st - 1 else cx))
        parts.append(f'<text x="{tx:.1f}" y="{top - 12:.1f}" text-anchor="{anchor}" fill="{th["muted"]}" font-size="10.5" font-weight="700">{_esc(st_lbl)}</text>')

    # Ribbons (cubic Bezier closed bands)
    for r in layout["ribbons"]:
        sk = (r["from_stage"], r["source"])
        dk = (r["to_stage"], r["target"])
        rh = max(1.5, r["value"] * scale)
        x0 = node_pos[sk]["x"] + node_w
        x1 = node_pos[dk]["x"]
        y0_top = src_offset[sk]
        y1_top = dst_offset[dk]
        src_offset[sk] += rh
        dst_offset[dk] += rh
        mx = (x0 + x1) * 0.5
        is_drop = _is_drop_label(r["target"], custom_drop) and not _is_drop_label(r["source"], custom_drop)
        col = th["drop"] if is_drop else node_color[sk]
        op = "0.42" if is_drop else "0.34"
        d_attr = (
            f"M{x0:.1f} {y0_top:.1f} C{mx:.1f} {y0_top:.1f} {mx:.1f} {y1_top:.1f} {x1:.1f} {y1_top:.1f} "
            f"L{x1:.1f} {y1_top + rh:.1f} C{mx:.1f} {y1_top + rh:.1f} {mx:.1f} {y0_top + rh:.1f} {x0:.1f} {y0_top + rh:.1f} Z"
        )
        tip = f"{r['source']} -> {r['target']}: {_fmt_num(r['value'])} ({r['share_pct']:.1f}%)"
        parts.append(f'<path d="{d_attr}" fill="{col}" fill-opacity="{op}"><title>{_esc(tip)}</title></path>')

    # Node bars & labels
    for si, col in enumerate(layout["columns"]):
        for n in col:
            key = (si, n["label"])
            p = node_pos[key]
            col_hex = node_color[key]
            tip = f"{layout['stages'][si]} / {n['label']}: {_fmt_num(n['value'])} ({n['share_pct']:.1f}%)"
            parts.append(f'<rect x="{p["x"]:.1f}" y="{p["y"]:.1f}" width="{node_w:.1f}" height="{p["h"]:.1f}" rx="3" fill="{col_hex}"><title>{_esc(tip)}</title></rect>')
            if si == n_st - 1:
                lx, anchor = p["x"] - 6.0, "end"
            else:
                lx, anchor = p["x"] + node_w + 6.0, "start"
            parts.append(f'<text x="{lx:.1f}" y="{p["y"] + p["h"] * 0.5 + 3.5:.1f}" text-anchor="{anchor}" fill="{th["text"]}" font-size="10" font-weight="600">{_esc(n["label"])} ({_fmt_num(n["value"])})</text>')

    # Drop-off callout badge in top right if detected
    if drop_info["top_leak"]:
        lk = drop_info["top_leak"]
        badge = f"Top leak: {lk['source']}→{lk['target']} (-{_fmt_num(lk['value'])})"
        bw = max(130.0, len(badge) * 6.0 + 18.0)
        parts.append(f'<rect x="{w - bw - 18:.1f}" y="16" width="{bw:.1f}" height="20" rx="10" fill="{th["badge_bg"]}"/>')
        parts.append(f'<text x="{w - bw * 0.5 - 18:.1f}" y="29.5" text-anchor="middle" fill="{th["badge_text"]}" font-size="9.5" font-weight="600">{_esc(badge)}</text>')

    parts.append("</svg>")
    return {
        "stage_count": n_st,
        "total_flow": total,
        "end_retention_pct": drop_info["end_retention_pct"],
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
        if name == "build_alluvial_layout":
            res = build_alluvial_layout(payload["stages"], payload["flows"])
        elif name == "compute_dropoff_metrics":
            res = compute_dropoff_metrics(payload["stages"], payload["flows"], drop_labels=payload.get("drop_labels"))
        elif name == "trace_cohort_paths":
            res = trace_cohort_paths(payload["stages"], payload["flows"], top_k=int(payload.get("top_k", 5)))
        elif name == "render_alluvial_svg":
            res = render_alluvial_svg(
                payload["stages"], payload["flows"],
                title=str(payload.get("title", "Alluvial Flow Diagram")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 780)), height=int(payload.get("height", 440)),
                drop_labels=payload.get("drop_labels"),
            )
        elif name == "export_alluvial_markdown":
            res = export_alluvial_markdown(payload["stages"], payload["flows"], top_k=int(payload.get("top_k", 6)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-stage alluvial flow SVG generator")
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
