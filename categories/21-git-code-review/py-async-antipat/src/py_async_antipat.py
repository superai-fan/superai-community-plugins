"""Python Asyncio Blocking & Anti-Pattern Lens (py-async-antipat).

Pure Python 3.12 stdlib static analyzer using ast.parse only:
- Blocking call detection inside async def bodies (time.sleep, open, input, sync clients)
- Unawaited module-local async function call detector
- Bare create_task() without retained strong reference detector
- Combined Markdown asyncio audit report renderer
"""

from __future__ import annotations

import argparse
import ast
import json
from typing import Any

PLUGIN_ID = "superai-py-async-antipat"

_BLOCKING_ATTR_CALLS: dict[str, str] = {
    "time.sleep": "Use `await asyncio.sleep(...)` instead of blocking `time.sleep`.",
    "os.read": "Offload blocking file I/O with `asyncio.to_thread`.",
    "os.write": "Offload blocking file I/O with `asyncio.to_thread`.",
    "threading.Lock.acquire": "Use `asyncio.Lock` inside async code.",
}

_BLOCKING_BARE_CALLS: dict[str, str] = {
    "open": "Offload synchronous file `open()` with `asyncio.to_thread` or async file adapter.",
    "input": "Blocking `input()` freezes the event loop; move to a worker thread.",
}


def _parse_source(source: str, filename: str = "<input>") -> ast.Module:
    if not isinstance(source, str) or not source.strip():
        raise ValueError("'source' must be a non-empty Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error in '{filename}' at line {exc.lineno}: {exc.msg}") from exc


def _call_dotted_name(func: ast.expr) -> str:
    parts: list[str] = []
    cur: ast.expr = func
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return ""


def _iter_async_functions(tree: ast.Module) -> list[tuple[str, ast.AsyncFunctionDef]]:
    found: list[tuple[str, ast.AsyncFunctionDef]] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, f"{prefix}{child.name}.")
            elif isinstance(child, ast.AsyncFunctionDef):
                found.append((f"{prefix}{child.name}", child))
                visit(child, f"{prefix}{child.name}.")
            elif isinstance(child, ast.FunctionDef):
                visit(child, f"{prefix}{child.name}.")

    visit(tree, "")
    return found


def detect_blocking_calls(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Find synchronous blocking calls inside `async def` functions."""
    tree = _parse_source(source, filename=filename)
    findings: list[dict[str, Any]] = []

    for qualname, fn in _iter_async_functions(tree):
        for node in ast.walk(fn):
            if not isinstance(node, ast.Call):
                continue
            dotted = _call_dotted_name(node.func)
            if dotted in _BLOCKING_ATTR_CALLS:
                findings.append(
                    {
                        "function": qualname,
                        "line": node.lineno,
                        "call": dotted,
                        "rule": "blocking_call_in_async",
                        "severity": "error",
                        "suggestion": _BLOCKING_ATTR_CALLS[dotted],
                    }
                )
            elif isinstance(node.func, ast.Name) and node.func.id in _BLOCKING_BARE_CALLS:
                findings.append(
                    {
                        "function": qualname,
                        "line": node.lineno,
                        "call": node.func.id,
                        "rule": "blocking_call_in_async",
                        "severity": "warning",
                        "suggestion": _BLOCKING_BARE_CALLS[node.func.id],
                    }
                )
            elif dotted == "sleep" and isinstance(node.func, ast.Name):
                findings.append(
                    {
                        "function": qualname,
                        "line": node.lineno,
                        "call": "sleep",
                        "rule": "possible_blocking_sleep",
                        "severity": "warning",
                        "suggestion": "Verify `sleep` is `asyncio.sleep` and awaited.",
                    }
                )

    findings.sort(key=lambda item: (item["line"], item["call"]))
    return {
        "filename": filename,
        "blocking_count": len(findings),
        "findings": findings,
    }


def _walk_without_nested_defs(node: ast.AST) -> list[ast.AST]:
    collected: list[ast.AST] = []

    def step(cur: ast.AST) -> None:
        collected.append(cur)
        for child in ast.iter_child_nodes(cur):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            step(child)

    for child in ast.iter_child_nodes(node):
        if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            step(child)
    return collected


def find_unawaited_coroutines(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Detect calls to module-local async def functions missing `await` or task wrapping."""
    tree = _parse_source(source, filename=filename)
    local_async = {stmt.name for stmt in tree.body if isinstance(stmt, ast.AsyncFunctionDef)}
    if not local_async:
        return {"filename": filename, "unawaited_count": 0, "findings": []}

    findings: list[dict[str, Any]] = []
    for qualname, fn in _iter_async_functions(tree):
        nodes = _walk_without_nested_defs(fn)
        awaited_calls: set[int] = set()
        task_arg_calls: set[int] = set()
        returned_calls: set[int] = set()

        for n in nodes:
            if isinstance(n, ast.Await) and isinstance(n.value, ast.Call):
                awaited_calls.add(id(n.value))
            elif isinstance(n, ast.Return) and isinstance(n.value, ast.Call):
                returned_calls.add(id(n.value))
            elif isinstance(n, ast.Call):
                dotted = _call_dotted_name(n.func)
                if dotted.endswith(("create_task", "gather", "wait_for", "ensure_future", "shield")):
                    for arg in n.args:
                        if isinstance(arg, ast.Call):
                            task_arg_calls.add(id(arg))

        for n in nodes:
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in local_async:
                cid = id(n)
                if cid not in awaited_calls and cid not in task_arg_calls and cid not in returned_calls:
                    findings.append(
                        {
                            "function": qualname,
                            "line": n.lineno,
                            "call": n.func.id,
                            "rule": "unawaited_coroutine",
                            "severity": "error",
                            "suggestion": f"Add `await {n.func.id}(...)` or wrap in `asyncio.create_task(...)`.",
                        }
                    )

    findings.sort(key=lambda item: (item["line"], item["call"]))
    return {
        "filename": filename,
        "unawaited_count": len(findings),
        "findings": findings,
    }


def _find_bare_create_tasks(tree: ast.Module) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for qualname, fn in _iter_async_functions(tree):
        for stmt in ast.walk(fn):
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                dotted = _call_dotted_name(stmt.value.func)
                if dotted.endswith("create_task"):
                    findings.append(
                        {
                            "function": qualname,
                            "line": stmt.lineno,
                            "call": dotted,
                            "rule": "unreferenced_create_task",
                            "severity": "warning",
                            "suggestion": "Save the returned Task in a variable or set to prevent premature GC.",
                        }
                    )
    return findings


def audit_async_antipatterns(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Run blocking-call, unawaited-coroutine, and bare create_task checks."""
    tree = _parse_source(source, filename=filename)
    blocking = detect_blocking_calls(source, filename=filename)
    unawaited = find_unawaited_coroutines(source, filename=filename)
    bare_tasks = _find_bare_create_tasks(tree)

    all_findings = sorted(
        blocking["findings"] + unawaited["findings"] + bare_tasks,
        key=lambda item: (item["line"], item["rule"]),
    )
    err_count = sum(1 for f in all_findings if f["severity"] == "error")
    warn_count = sum(1 for f in all_findings if f["severity"] == "warning")
    return {
        "filename": filename,
        "passed": err_count == 0,
        "total_findings": len(all_findings),
        "error_count": err_count,
        "warning_count": warn_count,
        "blocking_count": blocking["blocking_count"],
        "unawaited_count": unawaited["unawaited_count"],
        "bare_task_count": len(bare_tasks),
        "findings": all_findings,
    }


def render_async_report(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Render a Markdown asyncio audit summary with pass/fail status."""
    audit = audit_async_antipatterns(source, filename=filename)
    status = "PASS" if audit["passed"] else "FAIL"
    lines = [
        f"## Python Asyncio Audit: `{filename}` — `{status}`",
        "",
        f"- **Findings**: {audit['total_findings']} (errors: {audit['error_count']}, warnings: {audit['warning_count']})",
        f"- **Blocking**: {audit['blocking_count']} | **Unawaited**: {audit['unawaited_count']} | **Bare Tasks**: {audit['bare_task_count']}",
    ]
    if audit["findings"]:
        lines.extend(["", "### Findings"])
        for f in audit["findings"]:
            lines.append(
                f"- [{f['severity'].upper()}] L{f['line']} in `{f['function']}` (`{f['rule']}`): `{f['call']}` — {f['suggestion']}"
            )
    return {
        "passed": audit["passed"],
        "audit": audit,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_async_antipatterns",
        "description": "Detect blocking calls, unawaited coroutines, and bare create_task calls via AST.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "detect_blocking_calls",
        "description": "Detect synchronous blocking calls inside async def bodies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "find_unawaited_coroutines",
        "description": "Identify calls to module-local async def functions missing await or task wrapping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "render_async_report",
        "description": "Render a Markdown asyncio audit summary with pass/fail status and fixes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
            },
            "required": ["source"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    filename = str(args.get("filename", "<input>"))
    if name == "audit_async_antipatterns":
        return audit_async_antipatterns(source=args["source"], filename=filename)
    if name == "detect_blocking_calls":
        return detect_blocking_calls(source=args["source"], filename=filename)
    if name == "find_unawaited_coroutines":
        return find_unawaited_coroutines(source=args["source"], filename=filename)
    if name == "render_async_report":
        return render_async_report(source=args["source"], filename=filename)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Python Asyncio Blocking & Anti-Pattern Lens MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
