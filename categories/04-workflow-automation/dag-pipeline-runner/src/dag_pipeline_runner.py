"""Multi-step DAG workflow engine with topological sort, conditions, retries, and trace."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from typing import Any, Callable

PLUGIN_ID = "superai-dag-pipeline-runner"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_dag",
        "description": "Validate DAG nodes and dependencies, detect cycles, and return topological layers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["nodes"],
        },
    },
    {
        "name": "run_dag",
        "description": "Execute a DAG pipeline with declarative conditions, retries, and structured trace export.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "object"}},
                "context": {"type": "object", "default": {}},
                "stop_on_failure": {"type": "boolean", "default": True},
            },
            "required": ["nodes"],
        },
    },
    {
        "name": "export_dag_mermaid",
        "description": "Export a DAG definition and optional trace statuses as a Mermaid flowchart.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "object"}},
                "statuses": {"type": "object", "default": {}},
            },
            "required": ["nodes"],
        },
    },
]


def _lookup_path(data: dict[str, Any], path: str) -> tuple[bool, Any]:
    current: Any = data
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return False, None
    return True, current


def evaluate_condition(cond: dict[str, Any] | bool | None, state: dict[str, Any]) -> bool:
    if cond is None or cond is True:
        return True
    if cond is False:
        return False
    if not isinstance(cond, dict):
        raise ValueError(f"Condition must be dict, bool, or None, got {type(cond).__name__}")
    if "and" in cond:
        return all(evaluate_condition(c, state) for c in cond["and"])
    if "or" in cond:
        return any(evaluate_condition(c, state) for c in cond["or"])
    if "not" in cond:
        return not evaluate_condition(cond["not"], state)

    field = str(cond.get("field", ""))
    op = str(cond.get("op", "eq"))
    target = cond.get("value")
    exists, actual = _lookup_path(state, field)

    if op == "exists":
        return exists if target is None else (exists == bool(target))
    if not exists:
        return op == "ne" and target is not None
    if op == "eq":
        return actual == target
    if op == "ne":
        return actual != target
    if op == "gt":
        return actual > target
    if op == "gte":
        return actual >= target
    if op == "lt":
        return actual < target
    if op == "lte":
        return actual <= target
    if op == "in":
        return actual in (target or [])
    if op == "contains":
        return target in actual
    raise ValueError(f"Unsupported condition operator: {op!r}")


def validate_and_layer(nodes: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("nodes must be a non-empty list")
    by_id: dict[str, dict[str, Any]] = {}
    for node in nodes:
        nid = str(node.get("id", "")).strip()
        if not nid:
            raise ValueError("Every DAG node requires a non-empty id")
        if nid in by_id:
            raise ValueError(f"Duplicate DAG node id: {nid!r}")
        by_id[nid] = node

    adj: dict[str, list[str]] = defaultdict(list)
    indegree: dict[str, int] = {nid: 0 for nid in by_id}
    for nid, node in by_id.items():
        for dep in node.get("deps", []):
            dep_id = str(dep)
            if dep_id == nid:
                raise ValueError(f"Self-loop detected at node {nid!r}")
            if dep_id not in by_id:
                raise ValueError(f"Node {nid!r} references missing dependency {dep_id!r}")
            adj[dep_id].append(nid)
            indegree[nid] += 1

    frontier = sorted(nid for nid, deg in indegree.items() if deg == 0)
    layers: list[list[str]] = []
    order: list[str] = []
    while frontier:
        layers.append(frontier)
        next_frontier: list[str] = []
        for curr in frontier:
            order.append(curr)
            for nxt in sorted(adj[curr]):
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    next_frontier.append(nxt)
        frontier = sorted(next_frontier)

    if len(order) != len(by_id):
        remaining = sorted(nid for nid, deg in indegree.items() if deg > 0)
        raise ValueError(f"Cycle detected involving nodes: {remaining}")

    return {"valid": True, "node_count": len(by_id), "order": order, "layers": layers, "by_id": by_id}


def _default_handlers() -> dict[str, Callable[[dict[str, Any], dict[str, Any], int], Any]]:
    def act_noop(params: dict[str, Any], state: dict[str, Any], attempt: int) -> Any:
        return {"ok": True}

    def act_set_value(params: dict[str, Any], state: dict[str, Any], attempt: int) -> Any:
        return params.get("value")

    def act_merge_context(params: dict[str, Any], state: dict[str, Any], attempt: int) -> Any:
        merged = dict(state.get("context", {}))
        merged.update(params.get("data", {}))
        return merged

    def act_math_sum(params: dict[str, Any], state: dict[str, Any], attempt: int) -> Any:
        nums = params.get("values", [])
        return sum(float(n) for n in nums)

    def act_transform_text(params: dict[str, Any], state: dict[str, Any], attempt: int) -> Any:
        text = str(params.get("text", ""))
        mode = str(params.get("mode", "upper"))
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "strip":
            return text.strip()
        raise ValueError(f"Unknown transform_text mode: {mode!r}")

    def act_fail_until(params: dict[str, Any], state: dict[str, Any], attempt: int) -> Any:
        fail_times = int(params.get("fail_times", 1))
        if attempt <= fail_times:
            raise RuntimeError(f"Simulated failure on attempt {attempt}")
        return params.get("value", "recovered")

    return {
        "noop": act_noop,
        "set_value": act_set_value,
        "merge_context": act_merge_context,
        "math_sum": act_math_sum,
        "transform_text": act_transform_text,
        "fail_until": act_fail_until,
    }


def run_dag_pipeline(
    nodes: list[dict[str, Any]],
    context: dict[str, Any] | None = None,
    stop_on_failure: bool = True,
    handlers: dict[str, Callable[[dict[str, Any], dict[str, Any], int], Any]] | None = None,
) -> dict[str, Any]:
    plan = validate_and_layer(nodes)
    by_id: dict[str, dict[str, Any]] = plan["by_id"]
    registry = _default_handlers()
    if handlers:
        registry.update(handlers)

    state: dict[str, Any] = {"context": dict(context or {}), "steps": {}}
    statuses: dict[str, str] = {}
    trace: list[dict[str, Any]] = []
    halted = False

    for nid in plan["order"]:
        node = by_id[nid]
        deps = [str(d) for d in node.get("deps", [])]
        if halted and stop_on_failure:
            statuses[nid] = "skipped"
            trace.append({"id": nid, "status": "skipped", "reason": "pipeline_halted", "attempts": 0, "duration_ms": 0.0})
            continue

        if any(statuses.get(d) == "failed" for d in deps) and not node.get("run_on_failure", False):
            statuses[nid] = "skipped"
            trace.append({"id": nid, "status": "skipped", "reason": "upstream_failed", "attempts": 0, "duration_ms": 0.0})
            continue

        if not evaluate_condition(node.get("condition"), state):
            statuses[nid] = "skipped"
            trace.append({"id": nid, "status": "skipped", "reason": "condition_false", "attempts": 0, "duration_ms": 0.0})
            continue

        action_name = str(node.get("action", "noop"))
        if action_name not in registry:
            raise ValueError(f"Unknown action {action_name!r} on node {nid!r}")
        max_retries = max(0, int(node.get("retries", 0)))
        params = node.get("params", {}) or {}
        t0 = time.perf_counter()
        last_error: str | None = None
        output: Any = None
        attempts = 0
        succeeded = False

        for attempt in range(1, max_retries + 2):
            attempts = attempt
            try:
                output = registry[action_name](params, state, attempt)
                succeeded = True
                break
            except Exception as exc:  # noqa: BLE001
                last_error = f"{type(exc).__name__}: {exc}"

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        if succeeded:
            statuses[nid] = "success"
            state["steps"][nid] = output
            trace.append({"id": nid, "status": "success", "attempts": attempts, "duration_ms": elapsed_ms, "output": output})
        else:
            statuses[nid] = "failed"
            trace.append({"id": nid, "status": "failed", "attempts": attempts, "duration_ms": elapsed_ms, "error": last_error})
            if stop_on_failure:
                halted = True

    overall = "failed" if any(s == "failed" for s in statuses.values()) else "success"
    return {
        "status": overall,
        "layers": plan["layers"],
        "statuses": statuses,
        "outputs": state["steps"],
        "trace": trace,
    }


def export_mermaid(nodes: list[dict[str, Any]], statuses: dict[str, str] | None = None) -> str:
    plan = validate_and_layer(nodes)
    status_map = statuses or {}
    lines = ["flowchart TD"]
    for nid in plan["order"]:
        node = plan["by_id"][nid]
        label = str(node.get("label", nid)).replace('"', "'")
        st = status_map.get(nid)
        full_label = f"{label} ({st})" if st else label
        safe_id = nid.replace("-", "_")
        lines.append(f'    {safe_id}["{full_label}"]')
    for nid in plan["order"]:
        safe_to = nid.replace("-", "_")
        for dep in plan["by_id"][nid].get("deps", []):
            safe_from = str(dep).replace("-", "_")
            lines.append(f"    {safe_from} --> {safe_to}")
    return "\n".join(lines)


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if tool_name == "validate_dag":
            res = validate_and_layer(args.get("nodes", []))
            return {
                "ok": True,
                "result": {"valid": res["valid"], "node_count": res["node_count"], "order": res["order"], "layers": res["layers"]},
            }
        if tool_name == "run_dag":
            res = run_dag_pipeline(
                nodes=args.get("nodes", []),
                context=args.get("context", {}),
                stop_on_failure=bool(args.get("stop_on_failure", True)),
            )
            return {"ok": True, "result": res}
        if tool_name == "export_dag_mermaid":
            chart = export_mermaid(args.get("nodes", []), args.get("statuses", {}))
            return {"ok": True, "result": {"mermaid": chart}}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DAG Pipeline Runner plugin CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
