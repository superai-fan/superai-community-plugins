"""Declarative sequence diagram validator, SVG renderer, and Mermaid exporter."""

from __future__ import annotations

import argparse
from collections import Counter
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-diagram-seq-svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "actor_bg": "#eff6ff",
        "actor_stroke": "#2563eb",
        "lifeline": "#94a3b8",
        "msg": "#1e293b",
        "ret": "#475569",
        "note_bg": "#fef9c3",
        "note_stroke": "#ca8a04",
        "frame_bg": "#f8fafc",
        "frame_stroke": "#64748b",
        "text": "#0f172a",
        "muted": "#475569",
    },
    "dark": {
        "bg": "#0f172a",
        "actor_bg": "#1e3a8a",
        "actor_stroke": "#60a5fa",
        "lifeline": "#475569",
        "msg": "#e2e8f0",
        "ret": "#94a3b8",
        "note_bg": "#422006",
        "note_stroke": "#facc15",
        "frame_bg": "#1e293b",
        "frame_stroke": "#64748b",
        "text": "#f8fafc",
        "muted": "#94a3b8",
    },
}

_STEP_TYPES = ("message", "return", "async", "note", "alt", "opt", "loop", "else", "end")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_sequence_spec",
        "description": "Validate actor definitions, message endpoints, step kinds, and frame nesting.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}},
            "required": ["spec"],
        },
    },
    {
        "name": "render_sequence_svg",
        "description": "Render a zero-CDN standalone SVG sequence diagram with actors, messages, notes, and frames.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "render_sequence_mermaid",
        "description": "Convert a declarative sequence diagram JSON spec into Mermaid sequenceDiagram syntax.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}},
            "required": ["spec"],
        },
    },
    {
        "name": "summarize_interactions",
        "description": "Summarize actor fan-in, fan-out, message kinds, and busiest interaction pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}},
            "required": ["spec"],
        },
    },
]


def _normalize_spec(spec: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise ValueError("spec must be a dict")
    raw_actors = spec.get("actors")
    if not isinstance(raw_actors, list) or not raw_actors:
        raise ValueError("spec.actors must be a non-empty list")
    actors: list[dict[str, str]] = []
    for idx, raw in enumerate(raw_actors):
        if isinstance(raw, str):
            aid = raw.strip()
            actors.append({"id": aid, "label": aid})
        elif isinstance(raw, dict):
            aid = str(raw.get("id") or "").strip()
            if not aid:
                raise ValueError(f"actor at index {idx} missing id")
            actors.append({"id": aid, "label": str(raw.get("label") or aid).strip()})
        else:
            raise ValueError(f"invalid actor at index {idx}")
    steps = spec.get("steps") or []
    if not isinstance(steps, list):
        raise ValueError("spec.steps must be a list")
    return {
        "title": str(spec.get("title") or "Sequence Diagram").strip(),
        "actors": actors,
        "steps": steps,
    }


def validate_sequence_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """Validate actor uniqueness, step endpoints, and balanced alt/opt/loop frames."""
    norm = _normalize_spec(spec)
    issues: list[dict[str, str]] = []
    seen_actors: set[str] = set()
    for a in norm["actors"]:
        if a["id"] in seen_actors:
            issues.append({"severity": "error", "code": "duplicate_actor", "message": f"Duplicate actor: {a['id']}"})
        seen_actors.add(a["id"])

    stack: list[str] = []
    for idx, step in enumerate(norm["steps"], start=1):
        if not isinstance(step, dict):
            issues.append({"severity": "error", "code": "invalid_step", "message": f"Step {idx} must be a dict"})
            continue
        kind = str(step.get("type") or "message").strip().lower()
        if kind not in _STEP_TYPES:
            issues.append({"severity": "error", "code": "unknown_step_type", "message": f"Step {idx} unknown type: {kind}"})
            continue
        if kind in ("message", "return", "async"):
            src = str(step.get("from") or "").strip()
            dst = str(step.get("to") or "").strip()
            if src not in seen_actors:
                issues.append({"severity": "error", "code": "unknown_actor", "message": f"Step {idx} unknown from: {src}"})
            if dst not in seen_actors:
                issues.append({"severity": "error", "code": "unknown_actor", "message": f"Step {idx} unknown to: {dst}"})
        elif kind == "note":
            actor = str(step.get("actor") or "").strip()
            if actor and actor not in seen_actors:
                issues.append({"severity": "error", "code": "unknown_actor", "message": f"Step {idx} note unknown actor: {actor}"})
        elif kind in ("alt", "opt", "loop"):
            stack.append(kind)
        elif kind == "else":
            if not stack or stack[-1] != "alt":
                issues.append({"severity": "error", "code": "stray_else", "message": f"Step {idx} else outside alt block"})
        elif kind == "end":
            if not stack:
                issues.append({"severity": "error", "code": "stray_end", "message": f"Step {idx} unmatched end"})
            else:
                stack.pop()

    for unclosed in stack:
        issues.append({"severity": "error", "code": "unclosed_frame", "message": f"Unclosed {unclosed} block"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {"valid": errors == 0, "error_count": errors, "issues": issues}


def render_sequence_svg(spec: dict[str, Any], theme: str = "light") -> dict[str, Any]:
    """Render a zero-CDN standalone SVG sequence diagram."""
    norm = _normalize_spec(spec)
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    pal = _THEMES[theme]
    esc = html.escape
    actors = norm["actors"]
    actor_x = {a["id"]: 110 + i * 190 for i, a in enumerate(actors)}
    width = max(420, 220 + max(0, len(actors) - 1) * 190)

    top_y = 66
    box_w, box_h = 132, 38
    y = top_y + box_h + 26
    row_items: list[tuple[str, float, dict[str, Any]]] = []
    frame_stack: list[dict[str, Any]] = []
    frames: list[dict[str, Any]] = []

    for step in norm["steps"]:
        if not isinstance(step, dict):
            continue
        kind = str(step.get("type") or "message").strip().lower()
        if kind in ("alt", "opt", "loop"):
            frame_stack.append({"kind": kind, "label": str(step.get("label") or "").strip(), "y_start": y, "elses": []})
            y += 28
        elif kind == "else" and frame_stack:
            frame_stack[-1]["elses"].append((y, str(step.get("label") or "else").strip()))
            y += 24
        elif kind == "end" and frame_stack:
            fr = frame_stack.pop()
            fr["y_end"] = y + 8
            frames.append(fr)
            y += 20
        elif kind == "note":
            row_items.append((kind, y, step))
            y += 44
        elif kind in ("message", "return", "async"):
            src = str(step.get("from") or "")
            dst = str(step.get("to") or "")
            if src in actor_x and dst in actor_x:
                row_items.append((kind, y, step))
                y += 58 if src == dst else 46

    bottom_y = y + 16
    height = bottom_y + box_h + 24

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(norm["title"])}">',
        "<defs>",
        f'<marker id="arrow-solid" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{pal["msg"]}"/></marker>',
        f'<marker id="arrow-open" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M 0 0 L 10 5 L 0 10" fill="none" stroke="{pal["ret"]}" stroke-width="1.6"/></marker>',
        "</defs>",
        f'<rect width="{width}" height="{height}" rx="10" fill="{pal["bg"]}"/>',
        f'<text x="{width / 2:.0f}" y="34" text-anchor="middle" font-family="system-ui, sans-serif" '
        f'font-size="18" font-weight="700" fill="{pal["text"]}">{esc(norm["title"])}</text>',
    ]

    # Combined frames behind lifelines
    for fr in frames:
        fx = 28
        fw = width - 56
        fh = fr["y_end"] - fr["y_start"]
        parts.append(
            f'<rect x="{fx}" y="{fr["y_start"]}" width="{fw}" height="{fh}" rx="4" '
            f'fill="{pal["frame_bg"]}" fill-opacity="0.55" stroke="{pal["frame_stroke"]}" stroke-width="1.2"/>'
        )
        tag_txt = fr["kind"].upper()
        parts.append(
            f'<rect x="{fx}" y="{fr["y_start"]}" width="54" height="19" fill="{pal["frame_stroke"]}"/>'
            f'<text x="{fx + 27}" y="{fr["y_start"] + 13}" text-anchor="middle" font-family="monospace" '
            f'font-size="10" font-weight="700" fill="#ffffff">{esc(tag_txt)}</text>'
        )
        if fr["label"]:
            parts.append(
                f'<text x="{fx + 64}" y="{fr["y_start"] + 13}" font-family="system-ui, sans-serif" '
                f'font-size="11" fill="{pal["muted"]}">[{esc(fr["label"])}]</text>'
            )
        for ey, elabel in fr["elses"]:
            parts.append(
                f'<line x1="{fx}" y1="{ey}" x2="{fx + fw}" y2="{ey}" stroke="{pal["frame_stroke"]}" stroke-dasharray="5,4"/>'
                f'<text x="{fx + 10}" y="{ey + 14}" font-family="system-ui, sans-serif" '
                f'font-size="11" fill="{pal["muted"]}">[{esc(elabel)}]</text>'
            )

    # Lifelines & actor headers/footers
    for a in actors:
        cx = actor_x[a["id"]]
        parts.append(
            f'<line x1="{cx}" y1="{top_y + box_h}" x2="{cx}" y2="{bottom_y}" '
            f'stroke="{pal["lifeline"]}" stroke-dasharray="4,4" stroke-width="1.2"/>'
        )
        for by in (top_y, bottom_y):
            parts.append(
                f'<rect x="{cx - box_w / 2:.0f}" y="{by}" width="{box_w}" height="{box_h}" rx="6" '
                f'fill="{pal["actor_bg"]}" stroke="{pal["actor_stroke"]}" stroke-width="1.5"/>'
                f'<text x="{cx}" y="{by + 24}" text-anchor="middle" font-family="system-ui, sans-serif" '
                f'font-size="13" font-weight="600" fill="{pal["text"]}">{esc(a["label"])}</text>'
            )

    # Messages & notes
    for kind, ry, step in row_items:
        label = str(step.get("label") or "").strip()
        if kind == "note":
            aid = str(step.get("actor") or actors[0]["id"])
            cx = actor_x.get(aid, actor_x[actors[0]["id"]])
            nw = 160
            nx = max(16, min(width - nw - 16, cx - nw // 2))
            parts.append(
                f'<rect x="{nx}" y="{ry - 6}" width="{nw}" height="28" rx="4" '
                f'fill="{pal["note_bg"]}" stroke="{pal["note_stroke"]}" stroke-width="1"/>'
                f'<text x="{nx + nw / 2:.0f}" y="{ry + 12}" text-anchor="middle" font-family="system-ui, sans-serif" '
                f'font-size="11" fill="{pal["text"]}">{esc(label[:28])}</text>'
            )
            continue

        x1 = actor_x[str(step["from"])]
        x2 = actor_x[str(step["to"])]
        is_ret = kind == "return"
        stroke = pal["ret"] if is_ret else pal["msg"]
        dash = ' stroke-dasharray="6,4"' if is_ret else ""
        marker = "url(#arrow-open)" if (is_ret or kind == "async") else "url(#arrow-solid)"
        if x1 == x2:
            d = f"M {x1} {ry} L {x1 + 38} {ry} L {x1 + 38} {ry + 24} L {x1} {ry + 24}"
            parts.append(
                f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="1.5"{dash} marker-end="{marker}"/>'
                f'<text x="{x1 + 44}" y="{ry + 15}" font-family="system-ui, sans-serif" '
                f'font-size="11" fill="{pal["text"]}">{esc(label)}</text>'
            )
        else:
            mid = (x1 + x2) / 2
            parts.append(
                f'<line x1="{x1}" y1="{ry + 8}" x2="{x2}" y2="{ry + 8}" '
                f'stroke="{stroke}" stroke-width="1.6"{dash} marker-end="{marker}"/>'
                f'<text x="{mid:.0f}" y="{ry + 2}" text-anchor="middle" font-family="system-ui, sans-serif" '
                f'font-size="11" fill="{pal["text"]}">{esc(label)}</text>'
            )

    parts.append("</svg>")
    return {
        "width": width,
        "height": height,
        "theme": theme,
        "actor_count": len(actors),
        "svg": "\n".join(parts),
    }


def render_sequence_mermaid(spec: dict[str, Any]) -> dict[str, Any]:
    """Export declarative sequence diagram JSON as Mermaid sequenceDiagram code."""
    norm = _normalize_spec(spec)
    lines = ["sequenceDiagram"]
    for a in norm["actors"]:
        lines.append(f"    participant {a['id']} as {a['label']}")
    indent = 1
    for step in norm["steps"]:
        if not isinstance(step, dict):
            continue
        kind = str(step.get("type") or "message").strip().lower()
        pad = "    " * indent
        label = str(step.get("label") or "").strip()
        if kind == "message":
            lines.append(f"{pad}{step['from']}->>{step['to']}: {label}")
        elif kind == "return":
            lines.append(f"{pad}{step['from']}-->>{step['to']}: {label}")
        elif kind == "async":
            lines.append(f"{pad}{step['from']}-){step['to']}: {label}")
        elif kind == "note":
            actor = str(step.get("actor") or norm["actors"][0]["id"])
            lines.append(f"{pad}Note over {actor}: {label}")
        elif kind in ("alt", "opt", "loop"):
            lines.append(f"{pad}{kind} {label}".rstrip())
            indent += 1
        elif kind == "else":
            indent = max(1, indent - 1)
            lines.append(f"{'    ' * indent}else {label}".rstrip())
            indent += 1
        elif kind == "end":
            indent = max(1, indent - 1)
            lines.append(f"{'    ' * indent}end")
    return {"mermaid": "\n".join(lines), "actor_count": len(norm["actors"])}


def summarize_interactions(spec: dict[str, Any]) -> dict[str, Any]:
    """Compute message counts, actor fan-in/fan-out, and top edges."""
    norm = _normalize_spec(spec)
    fan_out: Counter[str] = Counter()
    fan_in: Counter[str] = Counter()
    by_kind: Counter[str] = Counter()
    edges: Counter[str] = Counter()
    for step in norm["steps"]:
        if not isinstance(step, dict):
            continue
        kind = str(step.get("type") or "message").strip().lower()
        if kind in ("message", "return", "async"):
            src = str(step.get("from") or "")
            dst = str(step.get("to") or "")
            fan_out[src] += 1
            fan_in[dst] += 1
            by_kind[kind] += 1
            edges[f"{src} -> {dst}"] += 1
    return {
        "actor_count": len(norm["actors"]),
        "message_count": sum(by_kind.values()),
        "by_kind": dict(by_kind),
        "fan_out": dict(fan_out),
        "fan_in": dict(fan_in),
        "top_edges": [{"edge": e, "count": c} for e, c in edges.most_common(5)],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "validate_sequence_spec":
        return validate_sequence_spec(args.get("spec"))
    if name == "render_sequence_svg":
        return render_sequence_svg(args.get("spec"), theme=str(args.get("theme", "light")))
    if name == "render_sequence_mermaid":
        return render_sequence_mermaid(args.get("spec"))
    if name == "summarize_interactions":
        return summarize_interactions(args.get("spec"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sequence diagram SVG/Mermaid CLI")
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
