"""Pure-stdlib multi-step wizard and onboarding state graph linter with Mermaid export."""

from __future__ import annotations

import argparse
from collections import deque
import json
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-wizard-flow-lint"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_wizard_graph",
        "description": "Validate a multi-step wizard graph for unreachable steps, dead ends, cycles, and back-nav traps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["start", "steps"],
        },
    },
    {
        "name": "analyze_step_balance",
        "description": "Analyze field-load balance, estimated duration, and progress-bar accuracy across steps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "steps": {"type": "array", "items": {"type": "object"}},
                "max_fields_per_step": {"type": "integer", "minimum": 1, "default": 6},
            },
            "required": ["start", "steps"],
        },
    },
    {
        "name": "enumerate_wizard_paths",
        "description": "Enumerate acyclic user paths from the start step to terminal steps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "steps": {"type": "array", "items": {"type": "object"}},
                "max_paths": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
            },
            "required": ["start", "steps"],
        },
    },
    {
        "name": "render_wizard_mermaid",
        "description": "Render a Mermaid flowchart TD diagram of the wizard state graph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "steps": {"type": "array", "items": {"type": "object"}},
                "direction": {"type": "string", "enum": ["TD", "LR"], "default": "TD"},
            },
            "required": ["start", "steps"],
        },
    },
]


def _step_edges(step: dict[str, Any]) -> list[tuple[str, str]]:
    edges: list[tuple[str, str]] = []
    if step.get("next"):
        edges.append((str(step["next"]), ""))
    for br in step.get("branches") or []:
        if isinstance(br, dict) and br.get("target"):
            edges.append((str(br["target"]), str(br.get("label") or br.get("condition") or "")))
    return edges


def _parse_graph(start: str, steps: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    step_map: dict[str, dict[str, Any]] = {}
    duplicates: list[str] = []
    for idx, step in enumerate(steps):
        if not isinstance(step, dict) or "id" not in step:
            raise ValueError(f"Step at index {idx} must be an object with 'id'")
        sid = str(step["id"]).strip()
        if not sid:
            raise ValueError(f"Step at index {idx} has an empty id")
        if sid in step_map:
            duplicates.append(sid)
        step_map[sid] = step
    return step_map, duplicates


def _find_cycles(start: str, step_map: dict[str, dict[str, Any]]) -> list[list[str]]:
    cycles: list[list[str]] = []
    if start not in step_map:
        return cycles
    state: dict[str, int] = {}
    stack: list[str] = []

    def dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for target, _ in _step_edges(step_map[node]):
            if target not in step_map:
                continue
            if state.get(target, 0) == 0:
                dfs(target)
            elif state.get(target) == 1:
                idx = stack.index(target)
                cycles.append(stack[idx:] + [target])
        stack.pop()
        state[node] = 2

    dfs(start)
    return cycles


def validate_wizard_graph(start: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate wizard state graph invariants and back-navigation safety."""
    step_map, duplicates = _parse_graph(start, steps)
    issues: list[dict[str, Any]] = []

    for dup in duplicates:
        issues.append({"severity": "error", "rule": "duplicate-step-id", "step": dup, "message": f"Duplicate step id '{dup}'."})

    if start not in step_map:
        issues.append({"severity": "error", "rule": "missing-start", "step": start, "message": f"Start step '{start}' does not exist."})
        return {"valid": False, "score": 0, "step_count": len(step_map), "reachable_count": 0, "issues": issues}

    missing_targets: list[tuple[str, str]] = []
    dead_ends: list[str] = []
    back_nav_issues: list[str] = []

    for sid, step in step_map.items():
        edges = _step_edges(step)
        is_terminal = bool(step.get("terminal", False))
        if not is_terminal and not edges:
            dead_ends.append(sid)
            issues.append({"severity": "error", "rule": "dead-end", "step": sid, "message": f"Non-terminal step '{sid}' has no outgoing transition."})
        if is_terminal and edges:
            issues.append({"severity": "warning", "rule": "terminal-has-exit", "step": sid, "message": f"Terminal step '{sid}' also defines outgoing transitions."})
        for target, _ in edges:
            if target not in step_map:
                missing_targets.append((sid, target))
                issues.append({"severity": "error", "rule": "missing-target", "step": sid, "message": f"Step '{sid}' references unknown target '{target}'."})
        if sid != start and not is_terminal and step.get("allow_back", True) is False:
            back_nav_issues.append(sid)
            issues.append({"severity": "warning", "rule": "back-nav-blocked", "step": sid, "message": f"Step '{sid}' disables back navigation."})

    # BFS reachability
    visited: set[str] = set()
    queue: deque[str] = deque([start])
    while queue:
        cur = queue.popleft()
        if cur in visited or cur not in step_map:
            continue
        visited.add(cur)
        for target, _ in _step_edges(step_map[cur]):
            if target in step_map and target not in visited:
                queue.append(target)

    unreachable = [sid for sid in step_map if sid not in visited]
    for sid in unreachable:
        issues.append({"severity": "warning", "rule": "unreachable-step", "step": sid, "message": f"Step '{sid}' is unreachable from '{start}'."})

    cycles = _find_cycles(start, step_map)
    for cyc in cycles:
        issues.append({"severity": "error", "rule": "cycle-detected", "step": cyc[0], "message": f"Cycle detected: {' -> '.join(cyc)}"})

    penalty = sum(20 if i["severity"] == "error" else 8 for i in issues)
    score = max(0, 100 - penalty)
    has_errors = any(i["severity"] == "error" for i in issues)
    return {
        "valid": not has_errors,
        "score": score,
        "step_count": len(step_map),
        "reachable_count": len(visited),
        "unreachable_steps": unreachable,
        "dead_ends": dead_ends,
        "cycles": cycles,
        "back_nav_blocked": back_nav_issues,
        "issue_count": len(issues),
        "issues": issues,
    }


def enumerate_wizard_paths(
    start: str,
    steps: list[dict[str, Any]],
    max_paths: int = 25,
) -> dict[str, Any]:
    """Enumerate acyclic paths from start to terminal steps."""
    step_map, _ = _parse_graph(start, steps)
    if start not in step_map:
        raise ValueError(f"Start step '{start}' not found")
    paths: list[dict[str, Any]] = []

    def dfs(node: str, trail: list[str]) -> None:
        if len(paths) >= max_paths:
            return
        step = step_map[node]
        edges = _step_edges(step)
        if step.get("terminal", False) or not edges:
            total_fields = sum(int(step_map[s].get("fields", 0)) for s in trail)
            est_sec = sum(int(step_map[s].get("estimated_seconds", max(10, int(step_map[s].get("fields", 0)) * 12))) for s in trail)
            paths.append(
                {
                    "steps": list(trail),
                    "length": len(trail),
                    "total_fields": total_fields,
                    "estimated_seconds": est_sec,
                    "reaches_terminal": bool(step.get("terminal", False)),
                }
            )
            return
        for target, _ in edges:
            if target in step_map and target not in trail:
                dfs(target, trail + [target])

    dfs(start, [start])
    lengths = [p["length"] for p in paths]
    return {
        "start": start,
        "path_count": len(paths),
        "min_length": min(lengths) if lengths else 0,
        "max_length": max(lengths) if lengths else 0,
        "truncated": len(paths) >= max_paths,
        "paths": paths,
    }


def analyze_step_balance(
    start: str,
    steps: list[dict[str, Any]],
    max_fields_per_step: int = 6,
) -> dict[str, Any]:
    """Analyze cognitive field load and progress-bar accuracy across steps."""
    step_map, _ = _parse_graph(start, steps)
    overloaded: list[dict[str, Any]] = []
    field_counts: list[int] = []
    for sid, step in step_map.items():
        fields = int(step.get("fields", 0))
        field_counts.append(fields)
        if fields > max_fields_per_step:
            overloaded.append(
                {
                    "step": sid,
                    "fields": fields,
                    "excess": fields - max_fields_per_step,
                    "recommendation": f"Split '{sid}' into {(fields + max_fields_per_step - 1) // max_fields_per_step} smaller steps.",
                }
            )

    paths_info = enumerate_wizard_paths(start, steps, max_paths=50)
    min_len = paths_info["min_length"]
    max_len = paths_info["max_length"]
    progress_drift = round(((max_len - min_len) / max_len) * 100.0, 1) if max_len > 0 else 0.0
    avg_fields = round(statistics.mean(field_counts), 2) if field_counts else 0.0
    stdev_fields = round(statistics.pstdev(field_counts), 2) if len(field_counts) > 1 else 0.0
    est_durations = [p["estimated_seconds"] for p in paths_info["paths"]]

    warnings: list[str] = []
    if progress_drift > 35.0:
        warnings.append(
            f"Progress bar drift is {progress_drift}% between shortest ({min_len}) and longest ({max_len}) paths; prefer dynamic progress labels."
        )
    if overloaded:
        warnings.append(f"{len(overloaded)} step(s) exceed max_fields_per_step={max_fields_per_step}.")

    return {
        "step_count": len(step_map),
        "total_fields": sum(field_counts),
        "avg_fields_per_step": avg_fields,
        "field_stdev": stdev_fields,
        "overloaded_steps": overloaded,
        "progress_drift_pct": progress_drift,
        "estimated_seconds_range": {
            "min": min(est_durations) if est_durations else 0,
            "max": max(est_durations) if est_durations else 0,
        },
        "balanced": not overloaded and progress_drift <= 35.0,
        "warnings": warnings,
    }


def _mermaid_label(text: str) -> str:
    return text.replace('"', "'").replace("[", "(").replace("]", ")")


def _mermaid_id(sid: str) -> str:
    cleaned = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in sid)
    return cleaned or "step"


def render_wizard_mermaid(
    start: str,
    steps: list[dict[str, Any]],
    direction: str = "TD",
) -> dict[str, Any]:
    """Render a Mermaid flowchart diagram for the wizard state graph."""
    if direction not in {"TD", "LR"}:
        raise ValueError("direction must be 'TD' or 'LR'")
    step_map, _ = _parse_graph(start, steps)
    lines = [f"flowchart {direction}"]
    for sid, step in step_map.items():
        mid = _mermaid_id(sid)
        title = _mermaid_label(str(step.get("title") or sid))
        fields = int(step.get("fields", 0))
        suffix = f" ({fields}f)" if fields > 0 else ""
        edges = _step_edges(step)
        if step.get("terminal", False):
            lines.append(f'    {mid}(["{title}{suffix}"])')
        elif len(edges) > 1:
            lines.append(f'    {mid}{{"{title}{suffix}"}}')
        else:
            lines.append(f'    {mid}["{title}{suffix}"]')

    for sid, step in step_map.items():
        src_id = _mermaid_id(sid)
        for target, label in _step_edges(step):
            dst_id = _mermaid_id(target)
            if label:
                safe_lbl = _mermaid_label(label)
                lines.append(f'    {src_id} -->|"{safe_lbl}"| {dst_id}')
            else:
                lines.append(f"    {src_id} --> {dst_id}")

    return {
        "direction": direction,
        "node_count": len(step_map),
        "mermaid": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-wizard-flow-lint."""
    args = arguments or {}
    if name == "validate_wizard_graph":
        if "start" not in args or "steps" not in args:
            raise ValueError("Missing required arguments: start, steps")
        return validate_wizard_graph(str(args["start"]), args["steps"])
    if name == "analyze_step_balance":
        if "start" not in args or "steps" not in args:
            raise ValueError("Missing required arguments: start, steps")
        return analyze_step_balance(
            str(args["start"]),
            args["steps"],
            max_fields_per_step=int(args.get("max_fields_per_step", 6)),
        )
    if name == "enumerate_wizard_paths":
        if "start" not in args or "steps" not in args:
            raise ValueError("Missing required arguments: start, steps")
        return enumerate_wizard_paths(
            str(args["start"]),
            args["steps"],
            max_paths=int(args.get("max_paths", 25)),
        )
    if name == "render_wizard_mermaid":
        if "start" not in args or "steps" not in args:
            raise ValueError("Missing required arguments: start, steps")
        return render_wizard_mermaid(
            str(args["start"]),
            args["steps"],
            direction=str(args.get("direction", "TD")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Step Form & Onboarding Flow Linter")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
