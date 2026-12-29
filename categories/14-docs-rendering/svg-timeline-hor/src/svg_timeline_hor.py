"""Horizontal multi-quarter product roadmap and milestone pure-SVG renderer."""

from __future__ import annotations

import argparse
from collections import Counter
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-timeline-hor"

_STATUS_COLORS: dict[str, str] = {
    "done": "#16a34a",
    "in_progress": "#2563eb",
    "planned": "#64748b",
    "at_risk": "#dc2626",
    "milestone": "#d97706",
}

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "lane_alt": "#f8fafc",
        "grid": "#e2e8f0",
        "text": "#0f172a",
        "muted": "#475569",
        "border": "#cbd5e1",
    },
    "dark": {
        "bg": "#0f172a",
        "lane_alt": "#1e293b",
        "grid": "#334155",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "border": "#475569",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_roadmap",
        "description": "Validate quarters, swimlanes, item spans, milestone positions, and statuses.",
        "inputSchema": {
            "type": "object",
            "properties": {"roadmap": {"type": "object"}},
            "required": ["roadmap"],
        },
    },
    {
        "name": "render_roadmap_svg",
        "description": "Render a zero-CDN horizontal multi-lane product roadmap SVG with milestones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roadmap": {"type": "object"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["roadmap"],
        },
    },
    {
        "name": "render_roadmap_markdown",
        "description": "Render a Markdown roadmap summary table grouped by swimlane.",
        "inputSchema": {
            "type": "object",
            "properties": {"roadmap": {"type": "object"}},
            "required": ["roadmap"],
        },
    },
    {
        "name": "summarize_roadmap",
        "description": "Compute status breakdown, lane counts, and milestone counts for a roadmap.",
        "inputSchema": {
            "type": "object",
            "properties": {"roadmap": {"type": "object"}},
            "required": ["roadmap"],
        },
    },
]


def _normalize_roadmap(roadmap: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(roadmap, dict):
        raise ValueError("roadmap must be a dict")
    quarters = roadmap.get("quarters")
    if not isinstance(quarters, list) or not quarters:
        raise ValueError("roadmap.quarters must be a non-empty list")
    q_labels = [str(q).strip() for q in quarters]
    lanes_raw = roadmap.get("lanes")
    if not isinstance(lanes_raw, list) or not lanes_raw:
        raise ValueError("roadmap.lanes must be a non-empty list")
    lanes: list[dict[str, Any]] = []
    for idx, lane in enumerate(lanes_raw):
        if not isinstance(lane, dict):
            raise ValueError(f"lane at index {idx} must be a dict")
        items = lane.get("items") or []
        if not isinstance(items, list):
            raise ValueError(f"lane {idx} items must be a list")
        lanes.append({"name": str(lane.get("name") or f"Lane {idx + 1}").strip(), "items": items})
    milestones = roadmap.get("milestones") or []
    return {
        "title": str(roadmap.get("title") or "Product Roadmap").strip(),
        "quarters": q_labels,
        "lanes": lanes,
        "milestones": milestones if isinstance(milestones, list) else [],
    }


def validate_roadmap(roadmap: dict[str, Any]) -> dict[str, Any]:
    """Check item bounds, statuses, and milestone positions against quarter count."""
    norm = _normalize_roadmap(roadmap)
    q_count = len(norm["quarters"])
    issues: list[dict[str, str]] = []

    for lane in norm["lanes"]:
        for idx, item in enumerate(lane["items"]):
            title = str(item.get("title") or f"Item {idx + 1}")
            start = float(item.get("start", 0))
            end = float(item.get("end", start + 1))
            status = str(item.get("status") or "planned").strip().lower()
            if start < 0 or end > q_count or end <= start:
                issues.append(
                    {
                        "severity": "error",
                        "code": "invalid_span",
                        "message": f"Item '{title}' span [{start}, {end}] invalid for {q_count} quarters",
                    }
                )
            if status not in _STATUS_COLORS:
                issues.append(
                    {
                        "severity": "warning",
                        "code": "unknown_status",
                        "message": f"Item '{title}' uses unknown status '{status}'",
                    }
                )

    for ms in norm["milestones"]:
        pos = float(ms.get("at", 0))
        label = str(ms.get("label") or "Milestone")
        if pos < 0 or pos > q_count:
            issues.append(
                {
                    "severity": "error",
                    "code": "invalid_milestone",
                    "message": f"Milestone '{label}' position {pos} out of [0, {q_count}]",
                }
            )

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "quarter_count": q_count,
        "lane_count": len(norm["lanes"]),
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def summarize_roadmap(roadmap: dict[str, Any]) -> dict[str, Any]:
    """Return status distribution, lane item counts, and milestone count."""
    norm = _normalize_roadmap(roadmap)
    status_counts: Counter[str] = Counter()
    by_lane: dict[str, int] = {}
    total_items = 0
    for lane in norm["lanes"]:
        by_lane[lane["name"]] = len(lane["items"])
        for item in lane["items"]:
            status_counts[str(item.get("status") or "planned").strip().lower()] += 1
            total_items += 1
    return {
        "title": norm["title"],
        "quarter_count": len(norm["quarters"]),
        "lane_count": len(norm["lanes"]),
        "item_count": total_items,
        "milestone_count": len(norm["milestones"]),
        "by_status": dict(status_counts),
        "by_lane": by_lane,
    }


def render_roadmap_svg(roadmap: dict[str, Any], theme: str = "light") -> dict[str, Any]:
    """Render a zero-CDN horizontal multi-lane product roadmap SVG."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    norm = _normalize_roadmap(roadmap)
    pal = _THEMES[theme]
    esc = html.escape

    q_count = len(norm["quarters"])
    lane_label_w = 148
    q_w = 160
    pad = 24
    top_y = 66
    q_head_h = 32
    item_h = 26
    item_gap = 8
    lane_pad = 12

    lane_heights = [max(48, lane_pad * 2 + max(1, len(ln["items"])) * (item_h + item_gap) - item_gap) for ln in norm["lanes"]]
    ms_strip_h = 40 if norm["milestones"] else 0
    legend_h = 34
    width = pad + lane_label_w + q_count * q_w + pad
    body_h = sum(lane_heights)
    height = top_y + q_head_h + ms_strip_h + body_h + legend_h + pad

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(norm["title"])}">',
        f'<rect width="{width}" height="{height}" rx="12" fill="{pal["bg"]}"/>',
        f'<text x="{pad}" y="36" font-family="system-ui, sans-serif" font-size="18" '
        f'font-weight="700" fill="{pal["text"]}">{esc(norm["title"])}</text>',
    ]

    grid_x = pad + lane_label_w
    grid_top = top_y + q_head_h
    grid_bot = grid_top + ms_strip_h + body_h

    for qi, qlabel in enumerate(norm["quarters"]):
        qx = grid_x + qi * q_w
        parts.append(
            f'<line x1="{qx}" y1="{top_y}" x2="{qx}" y2="{grid_bot}" stroke="{pal["grid"]}" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{qx + q_w / 2:.0f}" y="{top_y + 21}" text-anchor="middle" '
            f'font-family="system-ui, sans-serif" font-size="12" font-weight="700" fill="{pal["muted"]}">{esc(qlabel)}</text>'
        )
    parts.append(
        f'<line x1="{grid_x + q_count * q_w}" y1="{top_y}" x2="{grid_x + q_count * q_w}" y2="{grid_bot}" stroke="{pal["grid"]}" stroke-width="1"/>'
    )

    if norm["milestones"]:
        my = grid_top + 20
        parts.append(
            f'<text x="{pad}" y="{my + 4}" font-family="system-ui, sans-serif" font-size="11" '
            f'font-weight="700" fill="{pal["muted"]}">Milestones</text>'
        )
        for ms in norm["milestones"]:
            pos = max(0.0, min(float(q_count), float(ms.get("at", 0))))
            mx = grid_x + pos * q_w
            mlabel = str(ms.get("label") or "M")
            parts.append(
                f'<polygon points="{mx:.1f},{my - 8} {mx + 8:.1f},{my} {mx:.1f},{my + 8} {mx - 8:.1f},{my}" '
                f'fill="{_STATUS_COLORS["milestone"]}"/>'
            )
            parts.append(
                f'<text x="{mx:.1f}" y="{my + 19}" text-anchor="middle" font-family="system-ui, sans-serif" '
                f'font-size="10" fill="{pal["text"]}">{esc(mlabel[:18])}</text>'
            )

    cur_y = grid_top + ms_strip_h
    for li, (lane, lh) in enumerate(zip(norm["lanes"], lane_heights)):
        if li % 2 == 0:
            parts.append(
                f'<rect x="{pad}" y="{cur_y}" width="{width - pad * 2}" height="{lh}" fill="{pal["lane_alt"]}" fill-opacity="0.7"/>'
            )
        parts.append(
            f'<line x1="{pad}" y1="{cur_y}" x2="{width - pad}" y2="{cur_y}" stroke="{pal["border"]}" stroke-width="0.8"/>'
        )
        parts.append(
            f'<text x="{pad + 8}" y="{cur_y + lh / 2 + 4:.0f}" font-family="system-ui, sans-serif" '
            f'font-size="12" font-weight="700" fill="{pal["text"]}">{esc(lane["name"][:18])}</text>'
        )
        for ii, item in enumerate(lane["items"]):
            start = max(0.0, min(float(q_count), float(item.get("start", 0))))
            end = max(start + 0.1, min(float(q_count), float(item.get("end", start + 1))))
            bx = grid_x + start * q_w + 3
            bw = max(24.0, (end - start) * q_w - 6)
            by = cur_y + lane_pad + ii * (item_h + item_gap)
            status = str(item.get("status") or "planned").strip().lower()
            color = _STATUS_COLORS.get(status, _STATUS_COLORS["planned"])
            parts.append(
                f'<rect x="{bx:.1f}" y="{by}" width="{bw:.1f}" height="{item_h}" rx="5" fill="{color}"/>'
            )
            parts.append(
                f'<text x="{bx + 8:.1f}" y="{by + 17}" font-family="system-ui, sans-serif" '
                f'font-size="11" font-weight="600" fill="#ffffff">{esc(str(item.get("title") or "")[:24])}</text>'
            )
        cur_y += lh

    # Legend
    ly = grid_bot + 22
    lx = pad
    for st in ("done", "in_progress", "planned", "at_risk"):
        parts.append(f'<rect x="{lx}" y="{ly - 9}" width="12" height="12" rx="2" fill="{_STATUS_COLORS[st]}"/>')
        parts.append(
            f'<text x="{lx + 17}" y="{ly + 1}" font-family="system-ui, sans-serif" font-size="11" fill="{pal["muted"]}">{st.replace("_", " ")}</text>'
        )
        lx += 105

    parts.append("</svg>")
    return {
        "width": width,
        "height": height,
        "theme": theme,
        "svg": "\n".join(parts),
    }


def render_roadmap_markdown(roadmap: dict[str, Any]) -> dict[str, Any]:
    """Render a Markdown roadmap summary table grouped by swimlane."""
    norm = _normalize_roadmap(roadmap)
    lines = [
        f"# {norm['title']}",
        "",
        f"- **Horizon:** {', '.join(norm['quarters'])} | **Milestones:** {len(norm['milestones'])}",
        "",
        "| Lane | Item | Span | Status |",
        "| --- | --- | :---: | :---: |",
    ]
    for lane in norm["lanes"]:
        for item in lane["items"]:
            span = f"{item.get('start', 0)} -> {item.get('end', 1)}"
            st = str(item.get("status") or "planned")
            lines.append(f"| {lane['name']} | {item.get('title', '')} | `{span}` | {st} |")
    if norm["milestones"]:
        lines.extend(["", "## Milestones", ""])
        for ms in norm["milestones"]:
            lines.append(f"- **@{ms.get('at', 0)}** — {ms.get('label', 'Milestone')}")
    return {"markdown": "\n".join(lines) + "\n", "lane_count": len(norm["lanes"])}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "validate_roadmap":
        return validate_roadmap(args.get("roadmap"))
    if name == "render_roadmap_svg":
        return render_roadmap_svg(args.get("roadmap"), theme=str(args.get("theme", "light")))
    if name == "render_roadmap_markdown":
        return render_roadmap_markdown(args.get("roadmap"))
    if name == "summarize_roadmap":
        return summarize_roadmap(args.get("roadmap"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Horizontal roadmap SVG renderer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
