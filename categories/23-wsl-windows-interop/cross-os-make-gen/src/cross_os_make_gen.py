"""Declarative Taskfile to Makefile/SH Gen plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from typing import Any

PLUGIN_ID = "superai-cross-os-make-gen"

TASK_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
VAR_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
BS = chr(92)


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_makefile",
        "description": "Compile declarative JSON tasks and variables into a portable POSIX Makefile with .PHONY and help targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of task objects with name, cmds (list of strings), optional deps, desc, and phony boolean.",
                },
                "variables": {
                    "type": "object",
                    "description": "Optional Makefile default variables emitted with '?='.",
                },
                "default_goal": {
                    "type": "string",
                    "description": "Optional .DEFAULT_GOAL target (defaults to help).",
                },
                "include_help": {
                    "type": "boolean",
                    "description": "Emit a portable help target listing documented tasks (default true).",
                },
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "render_posix_runner",
        "description": "Generate a portable POSIX sh dispatcher script executing task dependencies in topological order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of task objects.",
                },
                "variables": {
                    "type": "object",
                    "description": "Optional default variable exports.",
                },
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "validate_task_graph",
        "description": "Validate task names, commands, missing dependencies, and cycle freedom.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of task objects.",
                },
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "plan_execution_order",
        "description": "Compute deterministic topological execution order for a target task.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of task objects.",
                },
                "target": {
                    "type": "string",
                    "description": "Task name to resolve.",
                },
            },
            "required": ["tasks", "target"],
        },
    },
]


def _normalize_tasks(tasks: Any) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list of objects")
    findings: list[dict[str, str]] = []
    seen: set[str] = set()
    normalized: list[dict[str, Any]] = []

    for idx, raw in enumerate(tasks):
        if not isinstance(raw, dict):
            raise ValueError(f"task at index {idx} must be an object")
        name = str(raw.get("name", "")).strip()
        if not name or not TASK_NAME_RE.match(name):
            findings.append(
                {
                    "code": "INVALID_TASK_NAME",
                    "severity": "error",
                    "target": name or f"index:{idx}",
                    "message": f"Task name '{name}' is invalid.",
                }
            )
            continue
        if name in seen:
            findings.append(
                {
                    "code": "DUPLICATE_TASK_NAME",
                    "severity": "error",
                    "target": name,
                    "message": f"Task '{name}' is defined more than once.",
                }
            )
            continue
        seen.add(name)
        cmds_raw = raw.get("cmds", [])
        if not isinstance(cmds_raw, list) or not all(isinstance(c, str) for c in cmds_raw):
            raise ValueError(f"task '{name}' cmds must be a list of strings")
        deps_raw = raw.get("deps", [])
        if not isinstance(deps_raw, list) or not all(isinstance(d, str) for d in deps_raw):
            raise ValueError(f"task '{name}' deps must be a list of strings")
        if not cmds_raw and not deps_raw:
            findings.append(
                {
                    "code": "EMPTY_TASK",
                    "severity": "warning",
                    "target": name,
                    "message": f"Task '{name}' has neither commands nor dependencies.",
                }
            )
        for cmd in cmds_raw:
            if "\n" in cmd or "\r" in cmd:
                findings.append(
                    {
                        "code": "MULTILINE_COMMAND",
                        "severity": "error",
                        "target": name,
                        "message": f"Task '{name}' contains a multiline command string.",
                    }
                )
            if re.search(r"[A-Za-z]:" + re.escape(BS), cmd):
                findings.append(
                    {
                        "code": "WIN_BACKSLASH_CMD",
                        "severity": "warning",
                        "target": name,
                        "message": f"Task '{name}' command references a Windows drive backslash path.",
                    }
                )
        normalized.append(
            {
                "name": name,
                "desc": str(raw.get("desc", "")).strip(),
                "deps": [d.strip() for d in deps_raw if d.strip()],
                "cmds": [c.strip() for c in cmds_raw if c.strip()],
                "phony": bool(raw.get("phony", True)),
            }
        )
    return normalized, findings


def _find_cycle(task_map: dict[str, dict[str, Any]]) -> list[str] | None:
    state: dict[str, int] = {}
    stack: list[str] = []

    def dfs(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for dep in task_map[node]["deps"]:
            if dep not in task_map:
                continue
            st = state.get(dep, 0)
            if st == 1:
                pos = stack.index(dep)
                return stack[pos:] + [dep]
            if st == 0:
                cyc = dfs(dep)
                if cyc:
                    return cyc
        stack.pop()
        state[node] = 2
        return None

    for name in task_map:
        if state.get(name, 0) == 0:
            found = dfs(name)
            if found:
                return found
    return None


def validate_task_graph(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate declarative task graph for naming, missing deps, and cycles."""
    norm_tasks, findings = _normalize_tasks(tasks)
    task_map = {t["name"]: t for t in norm_tasks}

    for task in norm_tasks:
        for dep in task["deps"]:
            if dep not in task_map:
                findings.append(
                    {
                        "code": "MISSING_DEPENDENCY",
                        "severity": "error",
                        "target": task["name"],
                        "message": f"Task '{task['name']}' depends on unknown task '{dep}'.",
                    }
                )

    cycle = _find_cycle(task_map)
    if cycle:
        findings.append(
            {
                "code": "CIRCULAR_DEPENDENCY",
                "severity": "error",
                "target": cycle[0],
                "message": f"Circular task dependency: {' -> '.join(cycle)}.",
            }
        )

    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "task_count": len(norm_tasks),
        "error_count": errors,
        "status": "pass" if errors == 0 else "fail",
        "cycle": cycle,
        "findings": findings,
    }


def plan_execution_order(tasks: list[dict[str, Any]], target: str) -> dict[str, Any]:
    """Compute deterministic post-order topological execution sequence for target."""
    validation = validate_task_graph(tasks)
    if validation["status"] != "pass":
        raise ValueError(f"invalid task graph: {validation['findings'][0]['message']}")
    norm_tasks, _ = _normalize_tasks(tasks)
    task_map = {t["name"]: t for t in norm_tasks}
    if target not in task_map:
        raise ValueError(f"unknown target task: {target}")

    visited: set[str] = set()
    order: list[str] = []

    def visit(name: str) -> None:
        if name in visited:
            return
        visited.add(name)
        for dep in task_map[name]["deps"]:
            visit(dep)
        order.append(name)

    visit(target)
    return {
        "target": target,
        "step_count": len(order),
        "order": order,
    }


def render_makefile(
    tasks: list[dict[str, Any]],
    variables: dict[str, str] | None = None,
    default_goal: str | None = None,
    include_help: bool = True,
) -> dict[str, Any]:
    """Compile validated task graph into a clean portable POSIX Makefile."""
    validation = validate_task_graph(tasks)
    if validation["status"] != "pass":
        raise ValueError(f"invalid task graph: {validation['findings'][0]['message']}")
    norm_tasks, _ = _normalize_tasks(tasks)

    lines: list[str] = [
        "# Generated portable POSIX Makefile",
        ".SUFFIXES:",
    ]
    goal = default_goal.strip() if isinstance(default_goal, str) and default_goal.strip() else ("help" if include_help else norm_tasks[0]["name"])
    lines.append(f".DEFAULT_GOAL := {goal}")

    if variables:
        if not isinstance(variables, dict):
            raise ValueError("variables must be a JSON object")
        lines.append("")
        for k in sorted(variables):
            if not VAR_NAME_RE.match(k):
                raise ValueError(f"invalid Makefile variable name: {k}")
            lines.append(f"{k} ?= {variables[k]}")

    phony_names = [t["name"] for t in norm_tasks if t["phony"]]
    if include_help and "help" not in phony_names:
        phony_names.insert(0, "help")
    if phony_names:
        lines.append("")
        lines.append(f".PHONY: {' '.join(phony_names)}")

    if include_help:
        lines.append("")
        lines.append("help: ## Show available targets")
        for t in norm_tasks:
            label = t["desc"] or "Run task"
            lines.append(f"\t@printf '%-18s %s\\n' {shlex.quote(t['name'])} {shlex.quote(label)}")

    for t in norm_tasks:
        lines.append("")
        dep_str = f" {' '.join(t['deps'])}" if t["deps"] else ""
        comment = f" ## {t['desc']}" if t["desc"] else ""
        lines.append(f"{t['name']}:{dep_str}{comment}")
        for cmd in t["cmds"]:
            lines.append(f"\t{cmd}")

    makefile = "\n".join(lines) + "\n"
    return {
        "task_count": len(norm_tasks),
        "default_goal": goal,
        "phony_targets": phony_names,
        "makefile": makefile,
    }


def render_posix_runner(
    tasks: list[dict[str, Any]],
    variables: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compile validated task graph into a minimal POSIX sh dispatcher script."""
    validation = validate_task_graph(tasks)
    if validation["status"] != "pass":
        raise ValueError(f"invalid task graph: {validation['findings'][0]['message']}")
    norm_tasks, _ = _normalize_tasks(tasks)

    lines: list[str] = [
        "#!/bin/sh",
        "set -eu",
        "",
    ]
    if variables:
        if not isinstance(variables, dict):
            raise ValueError("variables must be a JSON object")
        for k in sorted(variables):
            if not VAR_NAME_RE.match(k):
                raise ValueError(f"invalid variable name: {k}")
            lines.append(f": \"${{{k}:={variables[k]}}}\"")
            lines.append(f"export {k}")
        lines.append("")

    lines.append('target="${1:-help}"')
    lines.append('case "$target" in')
    for t in norm_tasks:
        plan = plan_execution_order(tasks, t["name"])["order"]
        lines.append(f"  {t['name']})")
        for step_name in plan:
            step = next(item for item in norm_tasks if item["name"] == step_name)
            for cmd in step["cmds"]:
                lines.append(f"    {cmd}")
        lines.append("    ;;")
    lines.append("  help|*)")
    for t in norm_tasks:
        desc = t["desc"] or "Run task"
        lines.append(f"    printf '%-18s %s\\n' {shlex.quote(t['name'])} {shlex.quote(desc)}")
    lines.append("    ;;")
    lines.append("esac")

    return {
        "task_count": len(norm_tasks),
        "script": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "render_makefile":
        return render_makefile(
            tasks=args["tasks"],
            variables=args.get("variables"),
            default_goal=args.get("default_goal"),
            include_help=bool(args.get("include_help", True)),
        )
    if name == "render_posix_runner":
        return render_posix_runner(
            tasks=args["tasks"],
            variables=args.get("variables"),
        )
    if name == "validate_task_graph":
        return validate_task_graph(tasks=args["tasks"])
    if name == "plan_execution_order":
        return plan_execution_order(tasks=args["tasks"], target=args["target"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Declarative Taskfile to Makefile/SH Gen CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to execute")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        parsed = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
