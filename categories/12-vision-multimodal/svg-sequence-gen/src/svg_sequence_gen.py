"""Pure-stdlib UML sequence-diagram DSL parser, validator, and accessible SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-svg-sequence-gen"
_SVG_NS = "http://www.w3.org/2000/svg"

_PART_RE = re.compile(r"^\s*(?:participant|actor)\s+([A-Za-z0-9_]+)(?:\s+as\s+(.+))?$", re.IGNORECASE)
_MSG_RE = re.compile(r"^\s*([A-Za-z0-9_]+)\s*(->>|-->>|->|-->)\s*([A-Za-z0-9_]+)\s*:\s*(.*)$")
_NOTE_RE = re.compile(r"^\s*note\s+over\s+([A-Za-z0-9_]+)(?:\s*,\s*([A-Za-z0-9_]+))?\s*:\s*(.+)$", re.IGNORECASE)
_FRAME_RE = re.compile(r"^\s*(alt|loop|opt|par)\s*(.*)$", re.IGNORECASE)
_ACT_RE = re.compile(r"^\s*(activate|deactivate)\s+([A-Za-z0-9_]+)\s*$", re.IGNORECASE)

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "box": "#f1f5f9",
        "box_stroke": "#2563eb",
        "lifeline": "#94a3b8",
        "arrow": "#334155",
        "active": "#bfdbfe",
        "active_stroke": "#2563eb",
        "frame": "#f8fafc",
        "frame_stroke": "#64748b",
        "note": "#fef3c7",
        "note_stroke": "#d97706",
        "text": "#0f172a",
        "muted": "#64748b",
    },
    "dark": {
        "bg": "#0f172a",
        "box": "#1e293b",
        "box_stroke": "#60a5fa",
        "lifeline": "#475569",
        "arrow": "#cbd5e1",
        "active": "#1e3a8a",
        "active_stroke": "#60a5fa",
        "frame": "#172033",
        "frame_stroke": "#64748b",
        "note": "#451a03",
        "note_stroke": "#fbbf24",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_sequence_dsl",
        "description": "Parse UML sequence DSL text into participants, events, frames, and notes.",
        "inputSchema": {
            "type": "object",
            "properties": {"dsl": {"type": "string"}},
            "required": ["dsl"],
        },
    },
    {
        "name": "validate_sequence_dsl",
        "description": "Validate balanced frames, activation blocks, and participant declarations.",
        "inputSchema": {
            "type": "object",
            "properties": {"dsl": {"type": "string"}},
            "required": ["dsl"],
        },
    },
    {
        "name": "compute_sequence_stats",
        "description": "Compute participant count, message count, self-calls, and busiest participant.",
        "inputSchema": {
            "type": "object",
            "properties": {"dsl": {"type": "string"}},
            "required": ["dsl"],
        },
    },
    {
        "name": "render_sequence_svg",
        "description": "Render an accessible dark/light UML sequence diagram SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dsl": {"type": "string"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["dsl"],
        },
    },
    {
        "name": "export_mermaid_sequence",
        "description": "Normalize sequence DSL text into clean Mermaid sequenceDiagram syntax.",
        "inputSchema": {
            "type": "object",
            "properties": {"dsl": {"type": "string"}},
            "required": ["dsl"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def parse_sequence_dsl(dsl: str) -> dict[str, Any]:
    """Parse sequence diagram DSL into structured JSON."""
    if not isinstance(dsl, str) or not dsl.strip():
        raise ValueError("dsl must be a non-empty string")
    participants: dict[str, dict[str, str]] = {}
    declared: set[str] = set()
    events: list[dict[str, Any]] = []
    frames: list[dict[str, Any]] = []
    frame_stack: list[dict[str, Any]] = []
    activations: list[dict[str, Any]] = []
    active_stacks: dict[str, list[int]] = {}
    issues: list[dict[str, Any]] = []
    row_idx = 0

    for lineno, raw in enumerate(dsl.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("%%") or line.lower() == "sequencediagram":
            continue
        pm = _PART_RE.match(line)
        if pm:
            pid = pm.group(1)
            lbl = (pm.group(2) or pid).strip()
            declared.add(pid)
            participants[pid] = {"id": pid, "label": lbl}
            continue
        am = _ACT_RE.match(line)
        if am:
            op, pid = am.group(1).lower(), am.group(2)
            participants.setdefault(pid, {"id": pid, "label": pid})
            if op == "activate":
                active_stacks.setdefault(pid, []).append(max(0, row_idx - 1))
            else:
                stk = active_stacks.get(pid, [])
                if stk:
                    start_r = stk.pop()
                    activations.append({"participant": pid, "start_row": start_r, "end_row": max(start_r, row_idx - 1)})
                else:
                    issues.append({"severity": "warning", "code": "unmatched_deactivate", "line": lineno, "message": f"Deactivate without activate for {pid}."})
            continue
        fm = _FRAME_RE.match(line)
        if fm:
            kind, label = fm.group(1).lower(), fm.group(2).strip()
            fr = {"kind": kind, "label": label, "start_row": row_idx, "end_row": row_idx, "line": lineno}
            frame_stack.append(fr)
            continue
        if line.lower() == "end":
            if frame_stack:
                fr = frame_stack.pop()
                fr["end_row"] = max(fr["start_row"], row_idx - 1)
                frames.append(fr)
            else:
                issues.append({"severity": "error", "code": "unmatched_end", "line": lineno, "message": "Unexpected 'end' without matching frame."})
            continue
        nm = _NOTE_RE.match(line)
        if nm:
            p1, p2, text = nm.group(1), (nm.group(2) or nm.group(1)), nm.group(3).strip()
            for pid in (p1, p2):
                participants.setdefault(pid, {"id": pid, "label": pid})
            events.append({"kind": "note", "from": p1, "to": p2, "text": text, "row": row_idx, "line": lineno})
            row_idx += 1
            continue
        mm = _MSG_RE.match(line)
        if mm:
            src, arrow, dst, text = mm.group(1), mm.group(2), mm.group(3), mm.group(4).strip()
            for pid in (src, dst):
                participants.setdefault(pid, {"id": pid, "label": pid})
            events.append({
                "kind": "message",
                "from": src,
                "to": dst,
                "arrow": arrow,
                "text": text,
                "dashed": arrow.startswith("--"),
                "async": arrow in ("->", "-->"),
                "self_call": src == dst,
                "row": row_idx,
                "line": lineno,
            })
            row_idx += 1
            continue
        issues.append({"severity": "warning", "code": "unrecognized_line", "line": lineno, "message": f"Ignored line: {line[:60]}"})

    for fr in frame_stack:
        issues.append({"severity": "error", "code": "unclosed_frame", "line": fr["line"], "message": f"Unclosed {fr['kind']} frame."})
    for pid, stk in active_stacks.items():
        if stk:
            issues.append({"severity": "warning", "code": "unclosed_activation", "line": 1, "message": f"Unclosed activation for {pid}."})
            for sr in stk:
                activations.append({"participant": pid, "start_row": sr, "end_row": max(sr, row_idx - 1)})

    return {
        "participants": list(participants.values()),
        "declared_ids": sorted(declared),
        "events": events,
        "frames": frames,
        "activations": activations,
        "row_count": max(1, row_idx),
        "issues": issues,
    }


def validate_sequence_dsl(dsl: str) -> dict[str, Any]:
    """Validate sequence DSL syntax and structural balance."""
    parsed = parse_sequence_dsl(dsl)
    issues = list(parsed["issues"])
    if parsed["declared_ids"]:
        decl = set(parsed["declared_ids"])
        for p in parsed["participants"]:
            if p["id"] not in decl:
                issues.append({"severity": "warning", "code": "undeclared_participant", "line": 1, "message": f"Participant '{p['id']}' not explicitly declared."})
    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def compute_sequence_stats(dsl: str) -> dict[str, Any]:
    """Compute summary metrics for a sequence diagram."""
    parsed = parse_sequence_dsl(dsl)
    msgs = [e for e in parsed["events"] if e["kind"] == "message"]
    counts: dict[str, int] = {p["id"]: 0 for p in parsed["participants"]}
    for m in msgs:
        counts[m["from"]] = counts.get(m["from"], 0) + 1
        if m["to"] != m["from"]:
            counts[m["to"]] = counts.get(m["to"], 0) + 1
    busiest = max(counts.items(), key=lambda kv: kv[1])[0] if counts else None
    return {
        "participant_count": len(parsed["participants"]),
        "message_count": len(msgs),
        "note_count": sum(1 for e in parsed["events"] if e["kind"] == "note"),
        "self_call_count": sum(1 for m in msgs if m["self_call"]),
        "frame_count": len(parsed["frames"]),
        "busiest_participant": busiest,
        "touch_counts": counts,
    }


def render_sequence_svg(
    dsl: str,
    title: str = "Sequence Diagram",
    theme: str = "light",
) -> dict[str, Any]:
    """Render an accessible dark/light UML sequence diagram SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    parsed = parse_sequence_dsl(dsl)
    parts_list = parsed["participants"]
    if not parts_list:
        raise ValueError("No participants found in sequence DSL")

    col_gap = 160
    box_w, box_h = 116, 36
    row_h = 46
    top_y = 66
    margin_x = 40
    w = margin_x * 2 + max(1, len(parts_list) - 1) * col_gap + box_w
    body_h = parsed["row_count"] * row_h + 24
    h = top_y + box_h + body_h + 44
    x_map = {p["id"]: margin_x + i * col_gap + box_w / 2.0 for i, p in enumerate(parts_list)}
    life_top = top_y + box_h
    life_bot = life_top + body_h

    def row_y(r: int) -> float:
        return life_top + 28 + r * row_h

    msgs_count = sum(1 for e in parsed["events"] if e["kind"] == "message")
    svg = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="seq-title seq-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="seq-title">{_esc(title)}</title>',
        f'<desc id="seq-desc">UML sequence diagram with {len(parts_list)} participants and {msgs_count} messages.</desc>',
        '<defs>',
        f'<marker id="seq-arr" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto"><polygon points="0 0, 10 3.5, 0 7" fill="{th["arrow"]}"/></marker>',
        f'<marker id="seq-open" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto"><polyline points="0 0, 9 3.5, 0 7" fill="none" stroke="{th["arrow"]}" stroke-width="1.4"/></marker>',
        '</defs>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="24" y="32" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]

    for fr in parsed["frames"]:
        fy1 = row_y(fr["start_row"]) - 22
        fy2 = row_y(fr["end_row"]) + 18
        fx1, fx2 = 22, w - 22
        svg.append(f'<rect x="{fx1}" y="{fy1:.1f}" width="{fx2 - fx1}" height="{max(30.0, fy2 - fy1):.1f}" rx="4" fill="{th["frame"]}" fill-opacity="0.6" stroke="{th["frame_stroke"]}" stroke-width="1.2"/>')
        tag = f"{fr['kind'].upper()}" + (f": {fr['label']}" if fr["label"] else "")
        svg.append(f'<rect x="{fx1}" y="{fy1:.1f}" width="{max(48, len(tag) * 7 + 16)}" height="18" fill="{th["frame_stroke"]}"/>')
        svg.append(f'<text x="{fx1 + 8}" y="{fy1 + 12.5:.1f}" fill="#ffffff" font-size="10" font-weight="600">{_esc(tag)}</text>')

    for p in parts_list:
        cx = x_map[p["id"]]
        svg.append(f'<line x1="{cx:.1f}" y1="{life_top}" x2="{cx:.1f}" y2="{life_bot}" stroke="{th["lifeline"]}" stroke-width="1.2" stroke-dasharray="4,4"/>')
        svg.append(f'<rect x="{cx - box_w / 2:.1f}" y="{top_y}" width="{box_w}" height="{box_h}" rx="6" fill="{th["box"]}" stroke="{th["box_stroke"]}" stroke-width="1.5"/>')
        svg.append(f'<text x="{cx:.1f}" y="{top_y + 22}" text-anchor="middle" fill="{th["text"]}" font-size="12" font-weight="600">{_esc(p["label"])}</text>')

    for act in parsed["activations"]:
        cx = x_map[act["participant"]]
        ay1 = row_y(act["start_row"]) - 8
        ay2 = row_y(act["end_row"]) + 10
        svg.append(f'<rect x="{cx - 5:.1f}" y="{ay1:.1f}" width="10" height="{max(16.0, ay2 - ay1):.1f}" fill="{th["active"]}" stroke="{th["active_stroke"]}" stroke-width="1"/>')

    for ev in parsed["events"]:
        y = row_y(ev["row"])
        if ev["kind"] == "note":
            x1, x2 = sorted([x_map[ev["from"]], x_map[ev["to"]]])
            nx = x1 - 46
            nw = max(92.0, (x2 - x1) + 92.0)
            svg.append(f'<rect x="{nx:.1f}" y="{y - 13:.1f}" width="{nw:.1f}" height="24" rx="4" fill="{th["note"]}" stroke="{th["note_stroke"]}" stroke-width="1"><title>{_esc(ev["text"])}</title></rect>')
            svg.append(f'<text x="{nx + nw / 2:.1f}" y="{y + 3:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="10.5">{_esc(ev["text"])}</text>')
        else:
            x1, x2 = x_map[ev["from"]], x_map[ev["to"]]
            dash = ' stroke-dasharray="5,3"' if ev["dashed"] else ""
            marker = "url(#seq-open)" if ev["async"] else "url(#seq-arr)"
            tip = f"{ev['from']} -> {ev['to']}: {ev['text']}"
            if ev["self_call"]:
                d = f"M {x1:.1f} {y - 8:.1f} L {x1 + 42:.1f} {y - 8:.1f} L {x1 + 42:.1f} {y + 12:.1f} L {x1:.1f} {y + 12:.1f}"
                svg.append(f'<path d="{d}" fill="none" stroke="{th["arrow"]}" stroke-width="1.4"{dash} marker-end="{marker}"><title>{_esc(tip)}</title></path>')
                svg.append(f'<text x="{x1 + 48:.1f}" y="{y + 5:.1f}" fill="{th["text"]}" font-size="10.5">{_esc(ev["text"])}</text>')
            else:
                svg.append(f'<line x1="{x1:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}" stroke="{th["arrow"]}" stroke-width="1.5"{dash} marker-end="{marker}"><title>{_esc(tip)}</title></line>')
                svg.append(f'<text x="{(x1 + x2) / 2:.1f}" y="{y - 6:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="10.5">{_esc(ev["text"])}</text>')

    svg.append("</svg>")
    return {
        "participant_count": len(parts_list),
        "message_count": msgs_count,
        "theme": t_key,
        "width": w,
        "height": h,
        "accessible": True,
        "svg": "\n".join(svg),
    }


def export_mermaid_sequence(dsl: str) -> dict[str, Any]:
    """Normalize sequence DSL into clean Mermaid sequenceDiagram text."""
    parsed = parse_sequence_dsl(dsl)
    lines = ["sequenceDiagram"]
    for p in parsed["participants"]:
        if p["label"] != p["id"]:
            lines.append(f"    participant {p['id']} as {p['label']}")
        else:
            lines.append(f"    participant {p['id']}")
    for ev in parsed["events"]:
        if ev["kind"] == "note":
            span = f"{ev['from']},{ev['to']}" if ev["from"] != ev["to"] else ev["from"]
            lines.append(f"    Note over {span}: {ev['text']}")
        else:
            lines.append(f"    {ev['from']}{ev['arrow']}{ev['to']}: {ev['text']}")
    return {"line_count": len(lines), "mermaid": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "parse_sequence_dsl":
            res = parse_sequence_dsl(payload["dsl"])
        elif name == "validate_sequence_dsl":
            res = validate_sequence_dsl(payload["dsl"])
        elif name == "compute_sequence_stats":
            res = compute_sequence_stats(payload["dsl"])
        elif name == "render_sequence_svg":
            res = render_sequence_svg(
                payload["dsl"],
                title=str(payload.get("title", "Sequence Diagram")),
                theme=str(payload.get("theme", "light")),
            )
        elif name == "export_mermaid_sequence":
            res = export_mermaid_sequence(payload["dsl"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="UML sequence diagram SVG generator")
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
