"""Pure-stdlib declarative workflow and CI graph linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-workflow-lint-check"

_SHA40_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_MUTABLE_REFS = {"main", "master", "dev", "develop", "head", "latest", "nightly", "canary"}
_INPUT_REF_RE = re.compile(r"\$\{\{\s*inputs\.([A-Za-z_][A-Za-z0-9_-]*)\s*\}\}")
_OUTPUT_REF_RE = re.compile(r"\$\{\{\s*steps\.([A-Za-z_][A-Za-z0-9_-]*)\.outputs\.([A-Za-z_][A-Za-z0-9_-]*)\s*\}\}")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_workflow",
        "description": "Lint a declarative workflow for cycles, unreachable steps, pinning, timeouts, and unused I/O.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workflow": {"type": "object"},
            },
            "required": ["workflow"],
        },
    },
    {
        "name": "check_graph_reachability",
        "description": "Check workflow DAG roots, sinks, unreachable nodes, topological order, and cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "entry_points": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "audit_action_pinning",
        "description": "Audit external action 'uses' references for full SHA pinning vs mutable refs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "check_io_contracts",
        "description": "Validate workflow inputs and outputs against step expression references.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workflow": {"type": "object"},
            },
            "required": ["workflow"],
        },
    },
    {
        "name": "score_ci_readiness",
        "description": "Emit a weighted 0-100 CI workflow readiness scorecard across 4 categories.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workflow": {"type": "object"},
            },
            "required": ["workflow"],
        },
    },
]


def _extract_steps(workflow: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(workflow, dict):
        raise ValueError("workflow must be an object")
    steps = workflow.get("steps")
    if isinstance(steps, list):
        return steps
    jobs = workflow.get("jobs")
    if isinstance(jobs, dict):
        return [{"id": k, **(v if isinstance(v, dict) else {})} for k, v in jobs.items()]
    raise ValueError("workflow must contain 'steps' (list) or 'jobs' (object)")


def check_graph_reachability(
    steps: list[dict[str, Any]],
    entry_points: list[str] | None = None,
) -> dict[str, Any]:
    """Analyze workflow graph topology, cycles, roots, sinks, and unreachable nodes."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")

    dup_ids: list[str] = []
    by_id: dict[str, dict[str, Any]] = {}
    for idx, s in enumerate(steps):
        if not isinstance(s, dict):
            continue
        sid = str(s.get("id") or f"step_{idx + 1}").strip()
        if sid in by_id:
            dup_ids.append(sid)
        else:
            by_id[sid] = s

    unknown_needs: list[dict[str, str]] = []
    indeg: dict[str, int] = {sid: 0 for sid in by_id}
    children: dict[str, list[str]] = {sid: [] for sid in by_id}
    for sid, s in by_id.items():
        needs_raw = s.get("needs", [])
        needs_list = [needs_raw] if isinstance(needs_raw, str) else list(needs_raw) if isinstance(needs_raw, list) else []
        valid_deps: set[str] = set()
        for dep in needs_list:
            dep_s = str(dep).strip()
            if dep_s not in by_id:
                unknown_needs.append({"step": sid, "missing_dep": dep_s})
            else:
                valid_deps.add(dep_s)
        indeg[sid] = len(valid_deps)
        for dep_s in valid_deps:
            children[dep_s].append(sid)

    roots = sorted(sid for sid, deg in indeg.items() if deg == 0)
    sinks = sorted(sid for sid, ch in children.items() if not ch)

    # Topological sort (Kahn) to detect cycles.
    indeg_work = dict(indeg)
    ready = sorted(roots)
    topo: list[str] = []
    while ready:
        cur = ready.pop(0)
        topo.append(cur)
        for ch in children[cur]:
            indeg_work[ch] -= 1
            if indeg_work[ch] == 0:
                ready.append(ch)
        ready.sort()
    cycle_nodes = sorted(sid for sid, deg in indeg_work.items() if deg > 0)

    # Reachability from declared entry_points (if provided) or roots.
    start_nodes = [e for e in (entry_points if entry_points is not None else roots) if e in by_id]
    visited: set[str] = set(start_nodes)
    q: deque[str] = deque(start_nodes)
    while q:
        cur = q.popleft()
        for ch in children[cur]:
            if ch not in visited:
                visited.add(ch)
                q.append(ch)
    unreachable = sorted(set(by_id.keys()) - visited)

    return {
        "step_count": len(by_id),
        "duplicate_ids": sorted(set(dup_ids)),
        "unknown_needs": unknown_needs,
        "roots": roots,
        "sinks": sinks,
        "topological_order": topo,
        "cycle_nodes": cycle_nodes,
        "unreachable_steps": unreachable,
    }


def audit_action_pinning(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit 'uses' references for full SHA pinning vs floating tags or mutable branches."""
    if not isinstance(steps, list):
        raise ValueError("steps must be a list")

    entries: list[dict[str, str]] = []
    pinned = 0
    floating = 0
    mutable = 0

    for idx, s in enumerate(steps):
        if not isinstance(s, dict):
            continue
        sid = str(s.get("id") or f"step_{idx + 1}")
        uses = s.get("uses")
        if not uses:
            continue
        uses_str = str(uses).strip()
        if uses_str.startswith("./") or uses_str.startswith("local:"):
            entries.append({"step": sid, "uses": uses_str, "status": "local"})
            continue
        if "@" not in uses_str:
            mutable += 1
            entries.append({"step": sid, "uses": uses_str, "status": "missing_ref"})
            continue
        _, ref = uses_str.rsplit("@", 1)
        if _SHA40_RE.match(ref):
            pinned += 1
            entries.append({"step": sid, "uses": uses_str, "status": "pinned_sha"})
        elif ref.lower() in _MUTABLE_REFS:
            mutable += 1
            entries.append({"step": sid, "uses": uses_str, "status": "mutable_branch"})
        else:
            floating += 1
            entries.append({"step": sid, "uses": uses_str, "status": "floating_tag"})

    return {
        "checked_count": len(entries),
        "pinned_sha_count": pinned,
        "floating_tag_count": floating,
        "mutable_ref_count": mutable,
        "all_pinned": mutable == 0 and floating == 0,
        "entries": entries,
    }


def check_io_contracts(workflow: dict[str, Any]) -> dict[str, Any]:
    """Validate workflow inputs and step outputs against expression references."""
    steps = _extract_steps(workflow)
    raw_inputs = workflow.get("inputs", {})
    declared_inputs = set(raw_inputs.keys()) if isinstance(raw_inputs, dict) else set(str(x) for x in raw_inputs) if isinstance(raw_inputs, list) else set()
    raw_outputs = workflow.get("outputs", {})
    declared_outputs = raw_outputs if isinstance(raw_outputs, dict) else {}

    step_outputs: dict[str, set[str]] = {}
    for idx, s in enumerate(steps):
        if isinstance(s, dict):
            sid = str(s.get("id") or f"step_{idx + 1}")
            outs = s.get("outputs", {})
            step_outputs[sid] = set(outs.keys()) if isinstance(outs, dict) else set(str(x) for x in outs) if isinstance(outs, list) else set()

    blob = json.dumps(steps, ensure_ascii=False) + " " + json.dumps(declared_outputs, ensure_ascii=False)
    used_inputs = set(_INPUT_REF_RE.findall(blob))
    used_outputs = set(_OUTPUT_REF_RE.findall(blob))

    undefined_inputs = sorted(used_inputs - declared_inputs)
    unused_inputs = sorted(declared_inputs - used_inputs)
    undefined_outputs: list[str] = []
    for sid, out_key in sorted(used_outputs):
        if sid not in step_outputs or out_key not in step_outputs[sid]:
            undefined_outputs.append(f"{sid}.{out_key}")

    used_out_pairs = {f"{sid}.{ok}" for sid, ok in used_outputs}
    unused_outputs = sorted(
        f"{sid}.{ok}"
        for sid, ok_set in step_outputs.items()
        for ok in ok_set
        if f"{sid}.{ok}" not in used_out_pairs
    )

    return {
        "valid": not undefined_inputs and not undefined_outputs,
        "declared_inputs": sorted(declared_inputs),
        "used_inputs": sorted(used_inputs),
        "undefined_inputs": undefined_inputs,
        "unused_inputs": unused_inputs,
        "undefined_outputs": undefined_outputs,
        "unused_outputs": unused_outputs,
    }


def lint_workflow(workflow: dict[str, Any]) -> dict[str, Any]:
    """Run comprehensive linting checks on a declarative workflow."""
    steps = _extract_steps(workflow)
    findings: list[dict[str, str]] = []

    def add(severity: str, code: str, message: str, step: str | None = None) -> None:
        item = {"severity": severity, "code": code, "message": message}
        if step:
            item["step"] = step
        findings.append(item)

    entry_points = workflow.get("entry_points")
    graph = check_graph_reachability(steps, entry_points=entry_points if isinstance(entry_points, list) else None)
    for dup in graph["duplicate_ids"]:
        add("high", "duplicate_step_id", f"Duplicate step id '{dup}'.", dup)
    for un in graph["unknown_needs"]:
        add("high", "unknown_dependency", f"Step '{un['step']}' references unknown need '{un['missing_dep']}'.", un["step"])
    for cyc in graph["cycle_nodes"]:
        add("high", "circular_dependency", f"Step '{cyc}' is part of a dependency cycle.", cyc)
    for ur in graph["unreachable_steps"]:
        add("medium", "unreachable_step", f"Step '{ur}' is unreachable from entry points.", ur)

    if not workflow.get("concurrency"):
        add("low", "missing_concurrency", "Define workflow concurrency limits to avoid overlapping runs.")

    for idx, s in enumerate(steps):
        if not isinstance(s, dict):
            continue
        sid = str(s.get("id") or f"step_{idx + 1}")
        if s.get("timeout_minutes") is None:
            add("medium", "missing_timeout", f"Step '{sid}' lacks timeout_minutes.", sid)
        retries = s.get("retries")
        if retries is not None and (int(retries) > 5 or int(retries) < 0):
            add("medium", "unsafe_retry_cap", f"Step '{sid}' has unsafe retries={retries} (expected 0..5).", sid)

    pin = audit_action_pinning(steps)
    for e in pin["entries"]:
        if e["status"] in ("mutable_branch", "missing_ref"):
            add("high", "unpinned_mutable_ref", f"Step '{e['step']}' uses mutable/missing ref '{e['uses']}'.", e["step"])
        elif e["status"] == "floating_tag":
            add("low", "floating_tag_ref", f"Step '{e['step']}' uses floating tag '{e['uses']}' instead of 40-char SHA.", e["step"])

    io_res = check_io_contracts(workflow)
    for ui in io_res["undefined_inputs"]:
        add("high", "undefined_input", f"Referenced input '{ui}' is not declared.")
    for ui in io_res["unused_inputs"]:
        add("low", "unused_input", f"Declared input '{ui}' is never referenced.")
    for uo in io_res["undefined_outputs"]:
        add("high", "undefined_output", f"Referenced step output '{uo}' is not declared.")
    for uo in io_res["unused_outputs"]:
        add("low", "unused_output", f"Declared step output '{uo}' is never consumed.")

    score = 100
    for f in findings:
        score -= 20 if f["severity"] == "high" else 8 if f["severity"] == "medium" else 3
    score = max(0, score)
    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")

    return {
        "workflow_name": str(workflow.get("name", "unnamed")),
        "step_count": len(steps),
        "score": score,
        "verdict": verdict,
        "finding_count": len(findings),
        "high_count": sum(1 for f in findings if f["severity"] == "high"),
        "findings": findings,
    }


def score_ci_readiness(workflow: dict[str, Any]) -> dict[str, Any]:
    """Compute a 4-category CI workflow readiness scorecard."""
    steps = _extract_steps(workflow)
    graph = check_graph_reachability(steps, entry_points=workflow.get("entry_points"))
    pin = audit_action_pinning(steps)
    io_res = check_io_contracts(workflow)
    lint = lint_workflow(workflow)

    graph_score = max(
        0,
        100 - len(graph["cycle_nodes"]) * 35 - len(graph["duplicate_ids"]) * 25
        - len(graph["unknown_needs"]) * 25 - len(graph["unreachable_steps"]) * 15,
    )
    pin_score = max(0, 100 - pin["mutable_ref_count"] * 35 - pin["floating_tag_count"] * 10)
    missing_timeouts = sum(1 for s in steps if isinstance(s, dict) and s.get("timeout_minutes") is None)
    rel_score = max(0, 100 - missing_timeouts * 15 - (0 if workflow.get("concurrency") else 10))
    contract_score = max(
        0,
        100 - len(io_res["undefined_inputs"]) * 25 - len(io_res["undefined_outputs"]) * 25
        - len(io_res["unused_inputs"]) * 5 - len(io_res["unused_outputs"]) * 5,
    )
    overall = round(graph_score * 0.35 + pin_score * 0.25 + rel_score * 0.20 + contract_score * 0.20, 1)
    return {
        "workflow_name": lint["workflow_name"],
        "overall_score": overall,
        "verdict": "pass" if overall >= 85 else ("warn" if overall >= 60 else "fail"),
        "dimensions": {
            "graph_integrity": graph_score,
            "action_pinning": pin_score,
            "reliability": rel_score,
            "io_contracts": contract_score,
        },
        "finding_count": lint["finding_count"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "lint_workflow":
            result = lint_workflow(args["workflow"])
        elif tool_name == "check_graph_reachability":
            result = check_graph_reachability(args["steps"], args.get("entry_points"))
        elif tool_name == "audit_action_pinning":
            result = audit_action_pinning(args["steps"])
        elif tool_name == "check_io_contracts":
            result = check_io_contracts(args["workflow"])
        elif tool_name == "score_ci_readiness":
            result = score_ci_readiness(args["workflow"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Declarative workflow graph linter")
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
