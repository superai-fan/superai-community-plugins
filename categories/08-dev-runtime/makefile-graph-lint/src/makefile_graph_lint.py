"""Pure-stdlib offline Makefile parser, dependency DAG planner, and linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-makefile-graph-lint"

_COMMON_PHONY = {
    "all", "clean", "test", "tests", "lint", "format", "fmt", "build", "check",
    "install", "uninstall", "help", "run", "dev", "deploy", "release", "docs", "typecheck",
}
_SPECIAL_TARGETS = {".PHONY", ".DEFAULT", ".SUFFIXES", ".PRECIOUS", ".INTERMEDIATE", ".SECONDARY", ".DELETE_ON_ERROR", ".EXPORT_ALL_VARIABLES", ".NOTPARALLEL", ".ONESHELL"}
_VAR_ASSIGN_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*(:=|\?=|\+=|::=|=)\s*(.*)$")
_RULE_RE = re.compile(r"^([^:=\t#]+?)\s*:(?!=)\s*(.*)$")
_VAR_REF_RE = re.compile(r"\$\(([A-Za-z_][A-Za-z0-9_.-]*)\)|\$\{([A-Za-z_][A-Za-z0-9_.-]*)\}")
_AUTO_VARS = {"@", "<", "^", "?", "*", "+", "|", "MAKE", "MAKEFLAGS", "CURDIR", "SHELL"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_makefile",
        "description": "Parse Makefile text into targets, prerequisites, .PHONY declarations, and variables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw Makefile text."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "lint_makefile",
        "description": "Lint a Makefile for cycles, duplicate targets, missing .PHONY, unused/undefined vars, and tab issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "plan_execution",
        "description": "Compute topological execution order for a target (defaults to first non-special target).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "target": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "find_cycles",
        "description": "Detect circular dependency cycles among Makefile targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "export_mermaid",
        "description": "Export the Makefile target dependency graph as a Mermaid flowchart LR diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
]


def _join_continuations(content: str) -> list[tuple[int, str]]:
    raw_lines = content.splitlines()
    out: list[tuple[int, str]] = []
    idx = 0
    while idx < len(raw_lines):
        start_ln = idx + 1
        cur = raw_lines[idx]
        if cur.startswith("\t"):
            out.append((start_ln, cur))
            idx += 1
            continue
        buf = [cur]
        while buf[-1].rstrip().endswith("\\") and idx + 1 < len(raw_lines):
            buf[-1] = buf[-1].rstrip()[:-1]
            idx += 1
            buf.append(raw_lines[idx].lstrip())
        out.append((start_ln, " ".join(buf)))
        idx += 1
    return out


def parse_makefile(content: str) -> dict[str, Any]:
    """Parse Makefile text into targets, .PHONY declarations, variables, and indent issues."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    targets: list[dict[str, Any]] = []
    target_map: dict[str, dict[str, Any]] = {}
    duplicates: list[dict[str, Any]] = []
    phony: list[str] = []
    variables: dict[str, dict[str, Any]] = {}
    referenced_vars: set[str] = set()
    space_indents: list[int] = []
    current_target: dict[str, Any] | None = None

    for lineno, line in _join_continuations(content):
        if line.startswith("\t"):
            if current_target is not None:
                current_target["recipes"].append(line[1:])
            for m in _VAR_REF_RE.finditer(line):
                referenced_vars.add(m.group(1) or m.group(2))
            continue

        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if line.startswith("  ") and current_target is not None and not _VAR_ASSIGN_RE.match(line):
            space_indents.append(lineno)
            continue

        for m in _VAR_REF_RE.finditer(line):
            referenced_vars.add(m.group(1) or m.group(2))

        if stripped.startswith(("ifeq", "ifneq", "ifdef", "ifndef", "else", "endif", "include ", "-include ", "export ")):
            continue

        vm = _VAR_ASSIGN_RE.match(line)
        if vm:
            vname, op, val = vm.group(1), vm.group(2), vm.group(3).split("#", 1)[0].strip()
            variables[vname] = {"name": vname, "operator": op, "value": val, "line": lineno}
            current_target = None
            continue

        rm = _RULE_RE.match(line)
        if rm:
            lhs = rm.group(1).strip()
            rhs = rm.group(2).split("#", 1)[0].strip()
            if ";" in rhs:
                prereq_part, inline_recipe = rhs.split(";", 1)
                inline_recipes = [inline_recipe.strip()] if inline_recipe.strip() else []
            else:
                prereq_part = rhs
                inline_recipes = []
            if "|" in prereq_part:
                normal_part, order_part = prereq_part.split("|", 1)
                prereqs = normal_part.split() + order_part.split()
            else:
                prereqs = prereq_part.split()

            if lhs == ".PHONY":
                for p in prereqs:
                    if p not in phony:
                        phony.append(p)
                current_target = None
                continue
            if lhs in _SPECIAL_TARGETS:
                current_target = None
                continue

            for tname in lhs.split():
                if tname in target_map:
                    duplicates.append({"target": tname, "line": lineno, "previous_line": target_map[tname]["line"]})
                rec: dict[str, Any] = {
                    "name": tname,
                    "line": lineno,
                    "prerequisites": prereqs,
                    "recipes": list(inline_recipes),
                    "is_phony": tname in phony,
                }
                targets.append(rec)
                target_map[tname] = rec
                current_target = rec

    phony_set = set(phony)
    for t in targets:
        t["is_phony"] = t["name"] in phony_set

    return {
        "target_count": len(target_map),
        "default_target": targets[0]["name"] if targets else None,
        "phony": phony,
        "variables": variables,
        "referenced_vars": sorted(referenced_vars),
        "duplicates": duplicates,
        "space_indent_lines": space_indents,
        "targets": list(target_map.values()),
        "all_rules": targets,
    }


def _find_cycles_internal(targets: list[dict[str, Any]]) -> list[list[str]]:
    graph: dict[str, list[str]] = {}
    for t in targets:
        bucket = graph.setdefault(t["name"], [])
        for dep in t["prerequisites"]:
            if dep not in bucket:
                bucket.append(dep)
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()
    state: dict[str, int] = {}
    stack: list[str] = []

    def dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in graph.get(node, []):
            if nxt not in graph:
                continue
            if state.get(nxt, 0) == 1:
                idx = stack.index(nxt)
                cyc = stack[idx:] + [nxt]
                sig = tuple(sorted(stack[idx:]))
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append(cyc)
            elif state.get(nxt, 0) == 0:
                dfs(nxt)
        stack.pop()
        state[node] = 2

    for tname in sorted(graph):
        if state.get(tname, 0) == 0:
            dfs(tname)
    return cycles


def find_cycles(content: str) -> dict[str, Any]:
    """Detect circular dependencies among Makefile targets."""
    parsed = parse_makefile(content)
    cycles = _find_cycles_internal(parsed["all_rules"])
    return {"has_cycles": len(cycles) > 0, "cycle_count": len(cycles), "cycles": cycles}


def plan_execution(content: str, target: str | None = None) -> dict[str, Any]:
    """Compute post-order dependency execution sequence for a target."""
    parsed = parse_makefile(content)
    tmap = {t["name"]: t for t in parsed["targets"]}
    if not tmap:
        raise ValueError("No targets found in Makefile")
    root = target or parsed["default_target"]
    if root not in tmap:
        raise ValueError(f"Unknown target '{root}'")

    order: list[str] = []
    visited: set[str] = set()
    visiting: set[str] = set()
    missing_prereqs: list[str] = []

    def visit(name: str) -> None:
        if name in visited:
            return
        if name in visiting:
            raise ValueError(f"Circular dependency detected involving '{name}'")
        visiting.add(name)
        for dep in tmap[name]["prerequisites"]:
            if dep in tmap:
                visit(dep)
            elif dep not in missing_prereqs:
                missing_prereqs.append(dep)
        visiting.remove(name)
        visited.add(name)
        order.append(name)

    visit(root)
    return {
        "target": root,
        "execution_order": order,
        "external_prerequisites": missing_prereqs,
    }


def lint_makefile(content: str) -> dict[str, Any]:
    """Run lint checks MK001-MK006 on a Makefile string."""
    parsed = parse_makefile(content)
    findings: list[dict[str, Any]] = []

    for cyc in _find_cycles_internal(parsed["all_rules"]):
        findings.append({"code": "MK001", "severity": "high", "line": 1, "message": f"Circular dependency: {' -> '.join(cyc)}"})
    for dup in parsed["duplicates"]:
        findings.append({"code": "MK002", "severity": "high", "line": dup["line"], "message": f"Duplicate target '{dup['target']}' (previous at line {dup['previous_line']})"})
    for t in parsed["targets"]:
        if t["name"] in _COMMON_PHONY and not t["is_phony"]:
            findings.append({"code": "MK003", "severity": "medium", "line": t["line"], "message": f"Common task target '{t['name']}' is missing from .PHONY"})

    defined_vars = set(parsed["variables"].keys())
    used_vars = set(parsed["referenced_vars"])
    for vname in sorted(defined_vars - used_vars):
        findings.append({"code": "MK004", "severity": "low", "line": parsed["variables"][vname]["line"], "message": f"Variable '{vname}' is defined but never referenced"})
    for vname in sorted(used_vars - defined_vars - _AUTO_VARS):
        findings.append({"code": "MK005", "severity": "low", "line": 1, "message": f"Variable '{vname}' is referenced but not defined in Makefile"})
    for ln in parsed["space_indent_lines"]:
        findings.append({"code": "MK006", "severity": "high", "line": ln, "message": "Recipe line appears indented with spaces instead of a tab"})

    penalty = sum(18 if f["severity"] == "high" else 8 if f["severity"] == "medium" else 4 for f in findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "target_count": parsed["target_count"],
        "finding_count": len(findings),
        "findings": findings,
    }


def export_mermaid(content: str) -> dict[str, Any]:
    """Export target dependency DAG as Mermaid flowchart LR."""
    parsed = parse_makefile(content)
    lines = ["flowchart LR"]
    tmap = {t["name"]: f"T{i}" for i, t in enumerate(parsed["targets"])}
    for name, nid in tmap.items():
        lines.append(f'    {nid}["{name}"]')
    edge_count = 0
    for t in parsed["targets"]:
        src = tmap[t["name"]]
        for dep in t["prerequisites"]:
            if dep in tmap:
                lines.append(f"    {src} --> {tmap[dep]}")
                edge_count += 1
    return {"target_count": len(tmap), "edge_count": edge_count, "mermaid": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "parse_makefile":
            result = parse_makefile(payload["content"])
        elif name == "lint_makefile":
            result = lint_makefile(payload["content"])
        elif name == "plan_execution":
            result = plan_execution(payload["content"], target=payload.get("target"))
        elif name == "find_cycles":
            result = find_cycles(payload["content"])
        elif name == "export_mermaid":
            result = export_mermaid(payload["content"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Makefile dependency graph linter")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
