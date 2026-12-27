"""Pure-Python AST intra-module call-graph builder (superai-py-callgraph-ast)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-py-callgraph-ast"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_call_graph",
        "description": "Extract caller-callee edges and fan-in/fan-out metrics from Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "detect_recursion",
        "description": "Detect direct self-recursion and mutual-recursion call cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "find_uncalled_functions",
        "description": "List functions with zero callers excluding entrypoints and test_* functions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "entrypoints": {"type": "array", "items": {"type": "string"}, "default": ["main"]},
            },
            "required": ["source"],
        },
    },
    {
        "name": "trace_call_chain",
        "description": "Find all reachable downstream callees from a starting function name.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "entry": {"type": "string"},
            },
            "required": ["source", "entry"],
        },
    },
    {
        "name": "render_call_mermaid",
        "description": "Export a Mermaid flowchart LR highlighting normal vs recursive call edges.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
]


def _extract_graph(source: str) -> tuple[dict[str, dict[str, Any]], dict[str, set[str]], dict[str, set[str]]]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    nodes: dict[str, dict[str, Any]] = {}
    fn_defs: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef, str | None]] = []

    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            nodes[stmt.name] = {"name": stmt.name, "line": stmt.lineno, "kind": "function"}
            fn_defs.append((stmt.name, stmt, None))
        elif isinstance(stmt, ast.ClassDef):
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    qname = f"{stmt.name}.{item.name}"
                    nodes[qname] = {"name": qname, "line": item.lineno, "kind": "method"}
                    fn_defs.append((qname, item, stmt.name))

    known = set(nodes.keys())
    callees: dict[str, set[str]] = {name: set() for name in known}
    callers: dict[str, set[str]] = {name: set() for name in known}

    for qname, fn_node, owner_cls in fn_defs:
        for sub in ast.walk(fn_node):
            if not isinstance(sub, ast.Call):
                continue
            target = ""
            if isinstance(sub.func, ast.Name) and sub.func.id in known:
                target = sub.func.id
            elif (
                owner_cls
                and isinstance(sub.func, ast.Attribute)
                and isinstance(sub.func.value, ast.Name)
                and sub.func.value.id in {"self", "cls"}
            ):
                cand = f"{owner_cls}.{sub.func.attr}"
                if cand in known:
                    target = cand
            if target:
                callees[qname].add(target)
                callers[target].add(qname)
    return nodes, callees, callers


def _find_cycles(callees: dict[str, set[str]]) -> list[list[str]]:
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()

    def dfs(start: str, node: str, path: list[str], visiting: set[str]) -> None:
        for nxt in sorted(callees.get(node, set())):
            if nxt == start:
                ring = path + [start]
                body = ring[:-1]
                sig = tuple(min(body[k:] + body[:k] for k in range(len(body))))
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append(ring)
            elif nxt not in visiting:
                visiting.add(nxt)
                path.append(nxt)
                dfs(start, nxt, path, visiting)
                path.pop()
                visiting.remove(nxt)

    for node in sorted(callees.keys()):
        dfs(node, node, [node], {node})
    return cycles


def build_call_graph(source: str) -> dict[str, Any]:
    nodes, callees, callers = _extract_graph(source)
    edges = [
        {"caller": src, "callee": dst}
        for src in sorted(callees.keys())
        for dst in sorted(callees[src])
    ]
    rows = []
    for name in sorted(nodes.keys()):
        rows.append({
            "name": name,
            "line": nodes[name]["line"],
            "kind": nodes[name]["kind"],
            "fan_in": len(callers[name]),
            "fan_out": len(callees[name]),
            "callees": sorted(callees[name]),
            "callers": sorted(callers[name]),
        })
    rows.sort(key=lambda r: (-(r["fan_in"] + r["fan_out"]), r["line"]))
    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": rows,
        "edges": edges,
    }


def detect_recursion(source: str) -> dict[str, Any]:
    _, callees, _ = _extract_graph(source)
    cycles = _find_cycles(callees)
    direct = sorted(ring[0] for ring in cycles if len(ring) == 2)
    mutual = [ring for ring in cycles if len(ring) > 2]
    return {
        "cycle_count": len(cycles),
        "direct_recursion": direct,
        "mutual_recursion": mutual,
    }


def find_uncalled_functions(source: str, entrypoints: list[str] | None = None) -> dict[str, Any]:
    nodes, _, callers = _extract_graph(source)
    allow = set(entrypoints or ["main"])
    uncalled = []
    for name in sorted(nodes.keys()):
        short = name.split(".")[-1]
        if name in allow or short in allow or short.startswith("test") or (short.startswith("__") and short.endswith("__")):
            continue
        if not callers[name]:
            uncalled.append({"name": name, "line": nodes[name]["line"], "kind": nodes[name]["kind"]})
    return {"uncalled_count": len(uncalled), "uncalled": uncalled}


def trace_call_chain(source: str, entry: str) -> dict[str, Any]:
    nodes, callees, _ = _extract_graph(source)
    if entry not in nodes:
        raise ValueError(f"Function '{entry}' not found in source")
    visited: set[str] = set()
    queue = deque(sorted(callees[entry]))
    while queue:
        cur = queue.popleft()
        if cur in visited or cur == entry:
            continue
        visited.add(cur)
        for nxt in sorted(callees.get(cur, set())):
            if nxt not in visited and nxt != entry:
                queue.append(nxt)
    return {
        "entry": entry,
        "reachable_count": len(visited),
        "reachable": sorted(visited),
    }


def render_call_mermaid(source: str) -> dict[str, Any]:
    nodes, callees, _ = _extract_graph(source)
    cycles = _find_cycles(callees)
    cyclic_edges: set[tuple[str, str]] = set()
    for ring in cycles:
        for i in range(len(ring) - 1):
            cyclic_edges.add((ring[i], ring[i + 1]))
    lines = ["flowchart LR"]
    for name in sorted(nodes.keys()):
        safe = name.replace(".", "_")
        lines.append(f'    {safe}["{name}"]')
    for src in sorted(callees.keys()):
        for dst in sorted(callees[src]):
            arrow = "-.->" if (src, dst) in cyclic_edges else "-->"
            lines.append(f"    {src.replace('.', '_')} {arrow} {dst.replace('.', '_')}")
    return {"cycle_count": len(cycles), "mermaid": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "build_call_graph":
            result = build_call_graph(source=params["source"])
        elif name == "detect_recursion":
            result = detect_recursion(source=params["source"])
        elif name == "find_uncalled_functions":
            result = find_uncalled_functions(source=params["source"], entrypoints=params.get("entrypoints"))
        elif name == "trace_call_chain":
            result = trace_call_chain(source=params["source"], entry=params["entry"])
        elif name == "render_call_mermaid":
            result = render_call_mermaid(source=params["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python AST Call-Graph Builder CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as err:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {err}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
