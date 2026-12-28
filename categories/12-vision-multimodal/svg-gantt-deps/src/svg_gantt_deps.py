"""Pure-stdlib PERT/CPM critical-path network diagram SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-svg-gantt-deps"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "card": "#f8fafc",
        "card_border": "#94a3b8",
        "crit_bg": "#fef2f2",
        "crit_border": "#dc2626",
        "edge": "#94a3b8",
        "crit_edge": "#dc2626",
        "text": "#0f172a",
        "muted": "#64748b",
        "divider": "#cbd5e1",
    },
    "dark": {
        "bg": "#0f172a",
        "card": "#1e293b",
        "card_border": "#64748b",
        "crit_bg": "#450a0a",
        "crit_border": "#f87171",
        "edge": "#64748b",
        "crit_edge": "#f87171",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "divider": "#475569",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_cpm_schedule",
        "description": "Compute forward/backward PERT/CPM schedule (ES, EF, LS, LF, slack, critical path, makespan).",
        "inputSchema": {
            "type": "object",
            "properties": {"tasks": {"type": "array"}},
            "required": ["tasks"],
        },
    },
    {
        "name": "detect_cycle_and_orphans",
        "description": "Validate task DAG for cycles, missing predecessor IDs, and isolated nodes.",
        "inputSchema": {
            "type": "object",
            "properties": {"tasks": {"type": "array"}},
            "required": ["tasks"],
        },
    },
    {
        "name": "simulate_task_delay",
        "description": "Add delay to a task and report makespan change and newly critical tasks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array"},
                "task_id": {"type": "string"},
                "delay": {"type": "number"},
            },
            "required": ["tasks", "task_id", "delay"],
        },
    },
    {
        "name": "render_pert_svg",
        "description": "Render an accessible dark/light PERT/CPM critical-path network diagram SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "export_cpm_markdown",
        "description": "Export CPM schedule table as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {"tasks": {"type": "array"}},
            "required": ["tasks"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _normalize(tasks: list[Any]) -> list[dict[str, Any]]:
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    seen: set[str] = set()
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(tasks):
        if not isinstance(raw, dict):
            raise ValueError(f"tasks[{idx}] must be an object")
        tid = str(raw.get("id") or f"T{idx + 1}").strip()
        if not tid:
            raise ValueError(f"tasks[{idx}] id cannot be empty")
        if tid in seen:
            raise ValueError(f"Duplicate task id: {tid!r}")
        seen.add(tid)
        name = str(raw.get("name") or tid).strip()
        dur = float(raw.get("duration", 0.0))
        if not math.isfinite(dur) or dur < 0:
            raise ValueError(f"Task {tid!r} duration must be non-negative")
        deps = [str(d).strip() for d in (raw.get("depends_on") or []) if str(d).strip()]
        norm.append({"id": tid, "name": name, "duration": dur, "depends_on": deps})
    return norm


def detect_cycle_and_orphans(tasks: list[Any]) -> dict[str, Any]:
    """Check task DAG for cycles, missing predecessor references, and isolated nodes."""
    norm = _normalize(tasks)
    ids = {t["id"] for t in norm}
    missing: list[dict[str, str]] = []
    indeg: dict[str, int] = {t["id"]: 0 for t in norm}
    adj: dict[str, list[str]] = {t["id"]: [] for t in norm}
    for t in norm:
        for d in t["depends_on"]:
            if d not in ids:
                missing.append({"task": t["id"], "missing_dep": d})
            else:
                adj[d].append(t["id"])
                indeg[t["id"]] += 1

    queue = deque([tid for tid, deg in indeg.items() if deg == 0])
    visited = 0
    while queue:
        u = queue.popleft()
        visited += 1
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)

    has_cycle = visited != len(norm)
    referenced = {d for t in norm for d in t["depends_on"] if d in ids}
    isolated = [
        t["id"] for t in norm
        if not [d for d in t["depends_on"] if d in ids] and t["id"] not in referenced
    ]
    return {
        "valid_dag": (not has_cycle and not missing),
        "has_cycle": has_cycle,
        "missing_deps": missing,
        "isolated_nodes": isolated,
        "node_count": len(norm),
    }


def compute_cpm_schedule(tasks: list[Any]) -> dict[str, Any]:
    """Run forward/backward CPM pass returning ES/EF/LS/LF/slack and critical path."""
    norm = _normalize(tasks)
    integrity = detect_cycle_and_orphans(tasks)
    if integrity["missing_deps"]:
        m0 = integrity["missing_deps"][0]
        raise ValueError(f"Task {m0['task']!r} depends on unknown task {m0['missing_dep']!r}")
    if integrity["has_cycle"]:
        raise ValueError("Task dependency graph contains a cycle")

    tmap = {t["id"]: t for t in norm}
    succ: dict[str, list[str]] = {t["id"]: [] for t in norm}
    indeg: dict[str, int] = {t["id"]: len(t["depends_on"]) for t in norm}
    for t in norm:
        for d in t["depends_on"]:
            succ[d].append(t["id"])

    # Kahn topological order
    q = deque([tid for tid in tmap if indeg[tid] == 0])
    order: list[str] = []
    while q:
        u = q.popleft()
        order.append(u)
        for v in succ[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)

    # Forward pass
    es: dict[str, float] = {}
    ef: dict[str, float] = {}
    level: dict[str, int] = {}
    for u in order:
        deps = tmap[u]["depends_on"]
        es[u] = max((ef[d] for d in deps), default=0.0)
        ef[u] = es[u] + tmap[u]["duration"]
        level[u] = max((level[d] + 1 for d in deps), default=0)

    makespan = max(ef.values(), default=0.0)

    # Backward pass
    ls: dict[str, float] = {}
    lf: dict[str, float] = {}
    for u in reversed(order):
        children = succ[u]
        lf[u] = min((ls[c] for c in children), default=makespan)
        ls[u] = lf[u] - tmap[u]["duration"]

    nodes = []
    critical_ids: list[str] = []
    for u in order:
        slack = ls[u] - es[u]
        is_crit = abs(slack) <= 1e-6
        if is_crit:
            critical_ids.append(u)
        nodes.append({
            "id": u,
            "name": tmap[u]["name"],
            "duration": round(tmap[u]["duration"], 2),
            "depends_on": tmap[u]["depends_on"],
            "level": level[u],
            "es": round(es[u], 2),
            "ef": round(ef[u], 2),
            "ls": round(ls[u], 2),
            "lf": round(lf[u], 2),
            "slack": round(slack, 2),
            "critical": is_crit,
        })

    edges = []
    for u in order:
        for v in succ[u]:
            edge_crit = (
                abs(ls[u] - es[u]) <= 1e-6
                and abs(ls[v] - es[v]) <= 1e-6
                and abs(ef[u] - es[v]) <= 1e-6
            )
            edges.append({"source": u, "target": v, "critical": edge_crit})

    return {
        "makespan": round(makespan, 2),
        "task_count": len(nodes),
        "critical_path": critical_ids,
        "column_count": (max(level.values()) + 1) if level else 0,
        "nodes": nodes,
        "edges": edges,
    }


def simulate_task_delay(tasks: list[Any], task_id: str, delay: float) -> dict[str, Any]:
    """Evaluate makespan shift when adding delay days to a single task."""
    d_val = float(delay)
    if not math.isfinite(d_val) or d_val < 0:
        raise ValueError("delay must be a non-negative finite number")
    base = compute_cpm_schedule(tasks)
    tid = str(task_id).strip()
    if tid not in {n["id"] for n in base["nodes"]}:
        raise ValueError(f"Unknown task_id: {tid!r}")
    updated = []
    for raw in _normalize(tasks):
        row = dict(raw)
        if row["id"] == tid:
            row["duration"] = row["duration"] + d_val
        updated.append(row)
    after = compute_cpm_schedule(updated)
    base_crit = set(base["critical_path"])
    new_crit = [x for x in after["critical_path"] if x not in base_crit]
    return {
        "task_id": tid,
        "delay": d_val,
        "baseline_makespan": base["makespan"],
        "new_makespan": after["makespan"],
        "makespan_delta": round(after["makespan"] - base["makespan"], 2),
        "newly_critical": new_crit,
    }


def export_cpm_markdown(tasks: list[Any]) -> dict[str, Any]:
    """Export CPM schedule as a Markdown table."""
    sched = compute_cpm_schedule(tasks)
    lines = ["| ID | Task | Dur | ES | EF | LS | LF | Slack | Critical |", "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for n in sched["nodes"]:
        c_flag = "yes" if n["critical"] else "no"
        lines.append(f"| {n['id']} | {n['name']} | {n['duration']:g} | {n['es']:g} | {n['ef']:g} | {n['ls']:g} | {n['lf']:g} | {n['slack']:g} | {c_flag} |")
    return {"makespan": sched["makespan"], "critical_path": sched["critical_path"], "markdown": "\n".join(lines)}


def render_pert_svg(
    tasks: list[Any],
    title: str = "PERT / CPM Network",
    theme: str = "light",
    width: int = 820,
    height: int = 440,
) -> dict[str, Any]:
    """Render an accessible dark/light PERT/CPM critical-path network diagram SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    sched = compute_cpm_schedule(tasks)

    cols: dict[int, list[dict[str, Any]]] = {}
    for n in sched["nodes"]:
        cols.setdefault(n["level"], []).append(n)
    n_cols = max(1, len(cols))
    max_rows = max(len(v) for v in cols.values())

    box_w, box_h = 132.0, 66.0
    gap_x, gap_y = 58.0, 28.0
    pad_x, top_pad, bot_pad = 30.0, 66.0, 38.0
    calc_w = int(pad_x * 2 + n_cols * box_w + max(0, n_cols - 1) * gap_x)
    calc_h = int(top_pad + max_rows * box_h + max(0, max_rows - 1) * gap_y + bot_pad)
    w = max(int(width), calc_w)
    h = max(int(height), calc_h)

    pos: dict[str, tuple[float, float]] = {}
    usable_h = h - top_pad - bot_pad
    for col_i in sorted(cols.keys()):
        items = cols[col_i]
        col_h = len(items) * box_h + max(0, len(items) - 1) * gap_y
        y0 = top_pad + (usable_h - col_h) * 0.5
        x0 = pad_x + col_i * (box_w + gap_x)
        for ri, node in enumerate(items):
            pos[node["id"]] = (x0, y0 + ri * (box_h + gap_y))

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="pt-title pt-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="pt-title">{_esc(title)}</title>',
        f'<desc id="pt-desc">PERT/CPM network with {sched["task_count"]} tasks, makespan {sched["makespan"]}, critical path: {", ".join(sched["critical_path"])}.</desc>',
        "<defs>",
        f'<marker id="arr-norm" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{th["edge"]}"/></marker>',
        f'<marker id="arr-crit" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{th["crit_edge"]}"/></marker>',
        "</defs>",
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">makespan: {sched["makespan"]:g} | critical path: {_esc(" -> ".join(sched["critical_path"]))}</text>',
    ]

    # Dependency edges
    for e in sched["edges"]:
        x1, y1 = pos[e["source"]]
        x2, y2 = pos[e["target"]]
        sx, sy = x1 + box_w, y1 + box_h * 0.5
        tx, ty = x2, y2 + box_h * 0.5
        col = th["crit_edge"] if e["critical"] else th["edge"]
        sw = "2.4" if e["critical"] else "1.4"
        mk = "arr-crit" if e["critical"] else "arr-norm"
        mx = (sx + tx) * 0.5
        parts.append(f'<path d="M{sx:.1f} {sy:.1f} C{mx:.1f} {sy:.1f} {mx:.1f} {ty:.1f} {tx:.1f} {ty:.1f}" fill="none" stroke="{col}" stroke-width="{sw}" marker-end="url(#{mk})"><title>{_esc(e["source"])} -> {_esc(e["target"])}</title></path>')

    # ES/EF/LS/LF/Slack node cards
    for n in sched["nodes"]:
        x, y = pos[n["id"]]
        bg = th["crit_bg"] if n["critical"] else th["card"]
        bd = th["crit_border"] if n["critical"] else th["card_border"]
        sw = "2.0" if n["critical"] else "1.2"
        lbl = n["name"] if len(n["name"]) <= 15 else n["name"][:14] + "…"
        tip = f"{n['id']} ({n['name']}): dur={n['duration']:g}, ES={n['es']:g}, EF={n['ef']:g}, LS={n['ls']:g}, LF={n['lf']:g}, slack={n['slack']:g}"
        parts.append(f'<g><title>{_esc(tip)}</title>')
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{box_w:.1f}" height="{box_h:.1f}" rx="6" fill="{bg}" stroke="{bd}" stroke-width="{sw}"/>')
        parts.append(f'<line x1="{x:.1f}" y1="{y + 22:.1f}" x2="{x + box_w:.1f}" y2="{y + 22:.1f}" stroke="{th["divider"]}" stroke-width="0.8"/>')
        parts.append(f'<line x1="{x:.1f}" y1="{y + 44:.1f}" x2="{x + box_w:.1f}" y2="{y + 44:.1f}" stroke="{th["divider"]}" stroke-width="0.8"/>')
        parts.append(f'<text x="{x + 8:.1f}" y="{y + 15:.1f}" fill="{th["muted"]}" font-size="9">ES:{n["es"]:g}</text>')
        parts.append(f'<text x="{x + box_w - 8:.1f}" y="{y + 15:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9">EF:{n["ef"]:g}</text>')
        parts.append(f'<text x="{x + box_w * 0.5:.1f}" y="{y + 37:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="10.5" font-weight="700">{_esc(lbl)}</text>')
        parts.append(f'<text x="{x + 8:.1f}" y="{y + 58:.1f}" fill="{th["muted"]}" font-size="9">LS:{n["ls"]:g}</text>')
        parts.append(f'<text x="{x + box_w * 0.5:.1f}" y="{y + 58:.1f}" text-anchor="middle" fill="{th["crit_border"] if n["critical"] else th["muted"]}" font-size="9" font-weight="600">S:{n["slack"]:g}</text>')
        parts.append(f'<text x="{x + box_w - 8:.1f}" y="{y + 58:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9">LF:{n["lf"]:g}</text>')
        parts.append("</g>")

    parts.append(f'<text x="20" y="{h - 14}" fill="{th["muted"]}" font-size="9.5">Red/highlighted path: critical (slack = 0) | S: total float/slack</text>')
    parts.append("</svg>")
    return {
        "task_count": sched["task_count"],
        "makespan": sched["makespan"],
        "critical_path": sched["critical_path"],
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
        if name == "compute_cpm_schedule":
            res = compute_cpm_schedule(payload["tasks"])
        elif name == "detect_cycle_and_orphans":
            res = detect_cycle_and_orphans(payload["tasks"])
        elif name == "simulate_task_delay":
            res = simulate_task_delay(payload["tasks"], payload["task_id"], payload["delay"])
        elif name == "render_pert_svg":
            res = render_pert_svg(
                payload["tasks"],
                title=str(payload.get("title", "PERT / CPM Network")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 820)), height=int(payload.get("height", 440)),
            )
        elif name == "export_cpm_markdown":
            res = export_cpm_markdown(payload["tasks"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="PERT/CPM network SVG generator")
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
