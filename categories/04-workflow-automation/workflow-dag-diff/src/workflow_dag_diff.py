"""Pure-stdlib workflow DAG revision differ and critical-path regression analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-workflow-dag-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_dag_structure",
        "description": "Compare nodes, dependency edges, and durations between v1 and v2 DAG step lists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "v1_steps": {"type": "array", "items": {"type": "object"}},
                "v2_steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["v1_steps", "v2_steps"],
        },
    },
    {
        "name": "compare_critical_paths",
        "description": "Compare CPM critical-path durations and bottleneck nodes between v1 and v2 DAGs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "v1_steps": {"type": "array", "items": {"type": "object"}},
                "v2_steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["v1_steps", "v2_steps"],
        },
    },
    {
        "name": "detect_serialization_regressions",
        "description": "Flag newly serialized bottlenecks and wave-width drops between v1 and v2 DAGs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "v1_steps": {"type": "array", "items": {"type": "object"}},
                "v2_steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["v1_steps", "v2_steps"],
        },
    },
    {
        "name": "check_backward_compat",
        "description": "Check whether in-flight v1 runs can safely resume on v2 DAG definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "v1_steps": {"type": "array", "items": {"type": "object"}},
                "v2_steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["v1_steps", "v2_steps"],
        },
    },
    {
        "name": "emit_dag_diff_report",
        "description": "Emit a combined JSON and Markdown DAG revision diff report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "v1_steps": {"type": "array", "items": {"type": "object"}},
                "v2_steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["v1_steps", "v2_steps"],
        },
    },
]


def _normalize(steps: list[dict[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(steps, list) or not steps:
        raise ValueError(f"{label} must be a non-empty list")
    nodes: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(steps):
        if not isinstance(raw, dict):
            raise ValueError(f"{label}[{idx}] must be an object")
        sid = str(raw.get("id", "")).strip()
        if not sid:
            raise ValueError(f"{label}[{idx}]: 'id' is required")
        if sid in nodes:
            raise ValueError(f"{label}: duplicate step id '{sid}'")
        dur = float(raw.get("duration", 1.0))
        if dur < 0:
            raise ValueError(f"{label}: step '{sid}' duration must be >= 0")
        deps_raw = raw.get("depends_on", raw.get("needs", []))
        if not isinstance(deps_raw, list):
            raise ValueError(f"{label}: step '{sid}' depends_on must be a list")
        nodes[sid] = {
            "id": sid,
            "duration": dur,
            "depends_on": sorted(set(str(d).strip() for d in deps_raw)),
        }
    for sid, node in nodes.items():
        for dep in node["depends_on"]:
            if dep not in nodes:
                raise ValueError(f"{label}: step '{sid}' depends on unknown step '{dep}'")
    return nodes


def _edge_set(nodes: dict[str, dict[str, Any]]) -> set[tuple[str, str]]:
    edges: set[tuple[str, str]] = set()
    for sid, node in nodes.items():
        for dep in node["depends_on"]:
            edges.add((dep, sid))
    return edges


def _compute_metrics(nodes: dict[str, dict[str, Any]]) -> dict[str, Any]:
    indeg = {sid: len(n["depends_on"]) for sid, n in nodes.items()}
    children: dict[str, list[str]] = {sid: [] for sid in nodes}
    for sid, n in nodes.items():
        for dep in n["depends_on"]:
            children[dep].append(sid)

    waves: list[list[str]] = []
    ready = sorted(sid for sid, d in indeg.items() if d == 0)
    topo: list[str] = []
    while ready:
        waves.append(ready)
        nxt: list[str] = []
        for sid in ready:
            topo.append(sid)
            for ch in children[sid]:
                indeg[ch] -= 1
                if indeg[ch] == 0:
                    nxt.append(ch)
        ready = sorted(nxt)

    if len(topo) != len(nodes):
        cycled = sorted(sid for sid, d in indeg.items() if d > 0)
        raise ValueError(f"dependency cycle detected involving: {cycled}")

    es: dict[str, float] = {}
    ef: dict[str, float] = {}
    for sid in topo:
        st = max((ef[d] for d in nodes[sid]["depends_on"]), default=0.0)
        es[sid] = st
        ef[sid] = st + nodes[sid]["duration"]

    total_dur = max(ef.values()) if ef else 0.0
    ls: dict[str, float] = {}
    lf: dict[str, float] = {}
    for sid in reversed(topo):
        fin = min((ls[c] for c in children[sid]), default=total_dur)
        lf[sid] = fin
        ls[sid] = fin - nodes[sid]["duration"]

    crit = [sid for sid in topo if abs(ls[sid] - es[sid]) <= 1e-9]
    return {
        "duration": round(total_dur, 3),
        "critical_path": crit,
        "wave_count": len(waves),
        "max_wave_width": max((len(w) for w in waves), default=0),
        "waves": waves,
    }


def _reachable_pairs(nodes: dict[str, dict[str, Any]]) -> set[tuple[str, str]]:
    """Return ordered pairs (u, v) where u is an ancestor of v."""
    children: dict[str, list[str]] = {sid: [] for sid in nodes}
    for sid, n in nodes.items():
        for dep in n["depends_on"]:
            children[dep].append(sid)
    pairs: set[tuple[str, str]] = set()
    for start in nodes:
        stack = list(children[start])
        seen: set[str] = set()
        while stack:
            cur = stack.pop()
            if cur not in seen:
                seen.add(cur)
                pairs.add((start, cur))
                stack.extend(children[cur])
    return pairs


def diff_dag_structure(v1_steps: list[dict[str, Any]], v2_steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare nodes, edges, and durations between two DAG revisions."""
    n1 = _normalize(v1_steps, "v1_steps")
    n2 = _normalize(v2_steps, "v2_steps")
    s1, s2 = set(n1.keys()), set(n2.keys())
    e1, e2 = _edge_set(n1), _edge_set(n2)

    dur_changes: list[dict[str, Any]] = []
    for sid in sorted(s1 & s2):
        d1, d2 = n1[sid]["duration"], n2[sid]["duration"]
        if abs(d1 - d2) > 1e-9:
            dur_changes.append({"id": sid, "before": d1, "after": d2, "delta": round(d2 - d1, 3)})

    return {
        "identical": s1 == s2 and e1 == e2 and not dur_changes,
        "added_steps": sorted(s2 - s1),
        "removed_steps": sorted(s1 - s2),
        "duration_changes": dur_changes,
        "added_edges": [{"from": a, "to": b} for a, b in sorted(e2 - e1)],
        "removed_edges": [{"from": a, "to": b} for a, b in sorted(e1 - e2)],
    }


def compare_critical_paths(v1_steps: list[dict[str, Any]], v2_steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare CPM critical paths and total durations between v1 and v2 DAGs."""
    n1 = _normalize(v1_steps, "v1_steps")
    n2 = _normalize(v2_steps, "v2_steps")
    m1 = _compute_metrics(n1)
    m2 = _compute_metrics(n2)
    delta = m2["duration"] - m1["duration"]
    pct = (delta / m1["duration"] * 100.0) if m1["duration"] > 0 else 0.0
    c1, c2 = set(m1["critical_path"]), set(m2["critical_path"])
    return {
        "v1_duration": m1["duration"],
        "v2_duration": m2["duration"],
        "duration_delta": round(delta, 3),
        "duration_delta_pct": round(pct, 2),
        "v1_critical_path": m1["critical_path"],
        "v2_critical_path": m2["critical_path"],
        "entered_critical_path": sorted(c2 - c1),
        "exited_critical_path": sorted(c1 - c2),
    }


def detect_serialization_regressions(v1_steps: list[dict[str, Any]], v2_steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect step pairs that became serialized and wave-width drops in v2."""
    n1 = _normalize(v1_steps, "v1_steps")
    n2 = _normalize(v2_steps, "v2_steps")
    m1 = _compute_metrics(n1)
    m2 = _compute_metrics(n2)
    r1 = _reachable_pairs(n1)
    r2 = _reachable_pairs(n2)
    common = sorted(set(n1.keys()) & set(n2.keys()))

    newly_serialized: list[dict[str, str]] = []
    for i in range(len(common)):
        for j in range(i + 1, len(common)):
            a, b = common[i], common[j]
            was_par = (a, b) not in r1 and (b, a) not in r1
            if was_par:
                if (a, b) in r2:
                    newly_serialized.append({"before": a, "after": b})
                elif (b, a) in r2:
                    newly_serialized.append({"before": b, "after": a})

    width_dropped = m2["max_wave_width"] < m1["max_wave_width"]
    wave_grew = m2["wave_count"] > m1["wave_count"]
    return {
        "has_regression": bool(newly_serialized or width_dropped),
        "v1_wave_count": m1["wave_count"],
        "v2_wave_count": m2["wave_count"],
        "v1_max_wave_width": m1["max_wave_width"],
        "v2_max_wave_width": m2["max_wave_width"],
        "wave_grew": wave_grew,
        "newly_serialized_pairs": newly_serialized,
    }


def check_backward_compat(v1_steps: list[dict[str, Any]], v2_steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate whether in-flight v1 runs can safely resume on v2 DAG definitions."""
    diff = diff_dag_structure(v1_steps, v2_steps)
    n1 = _normalize(v1_steps, "v1_steps")
    n2 = _normalize(v2_steps, "v2_steps")
    issues: list[dict[str, str]] = []

    for rem in diff["removed_steps"]:
        issues.append({"severity": "high", "code": "removed_step", "message": f"Step '{rem}' removed; in-flight checkpoints referencing it may fail."})
    for sid in sorted(set(n1.keys()) & set(n2.keys())):
        added_deps = sorted(set(n2[sid]["depends_on"]) - set(n1[sid]["depends_on"]))
        if added_deps:
            issues.append({"severity": "medium", "code": "new_dependency_on_existing_step", "message": f"Existing step '{sid}' gained new dependencies: {added_deps}."})

    compatible = not any(i["severity"] == "high" for i in issues)
    return {
        "compatible": compatible,
        "verdict": "breaking" if not compatible else ("caution" if issues else "safe"),
        "issue_count": len(issues),
        "issues": issues,
    }


def emit_dag_diff_report(v1_steps: list[dict[str, Any]], v2_steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Produce combined JSON and Markdown summary of DAG revision differences."""
    struct = diff_dag_structure(v1_steps, v2_steps)
    cp = compare_critical_paths(v1_steps, v2_steps)
    ser = detect_serialization_regressions(v1_steps, v2_steps)
    compat = check_backward_compat(v1_steps, v2_steps)
    lines = [
        "# DAG Revision Diff Report",
        "",
        f"- Duration: {cp['v1_duration']} -> {cp['v2_duration']} ({cp['duration_delta']:+} / {cp['duration_delta_pct']:+}%)",
        f"- Added steps: {', '.join(struct['added_steps']) or 'none'}",
        f"- Removed steps: {', '.join(struct['removed_steps']) or 'none'}",
        f"- Serialization regression: {'YES' if ser['has_regression'] else 'NO'}",
        f"- Backward compatibility: {compat['verdict'].upper()}",
    ]
    return {
        "structure": struct,
        "critical_path": cp,
        "serialization": ser,
        "compatibility": compat,
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "diff_dag_structure":
            result = diff_dag_structure(args["v1_steps"], args["v2_steps"])
        elif tool_name == "compare_critical_paths":
            result = compare_critical_paths(args["v1_steps"], args["v2_steps"])
        elif tool_name == "detect_serialization_regressions":
            result = detect_serialization_regressions(args["v1_steps"], args["v2_steps"])
        elif tool_name == "check_backward_compat":
            result = check_backward_compat(args["v1_steps"], args["v2_steps"])
        elif tool_name == "emit_dag_diff_report":
            result = emit_dag_diff_report(args["v1_steps"], args["v2_steps"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Workflow DAG revision differ")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
