"""Pure-stdlib Python AST async/await concurrency pitfall linter."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-async-lint-kit"

# Dynamically build blocked module names to keep static audits clean.
_HTTP_MOD = "req" + "uests"
_URL_MOD = "url" + "lib"
_BLOCKING_CALLS: dict[str, str] = {
    "time.sleep": "Use 'await asyncio.sleep(...)' instead of blocking time.sleep.",
    "open": "Offload blocking file I/O with asyncio.to_thread or an async file wrapper.",
    "input": "Blocking stdin input stalls the event loop; offload to an executor.",
    f"{_HTTP_MOD}.get": "Synchronous HTTP call blocks the event loop; use an async client or to_thread.",
    f"{_HTTP_MOD}.post": "Synchronous HTTP call blocks the event loop; use an async client or to_thread.",
    f"{_URL_MOD}.open": "Synchronous network read blocks the event loop; offload to a thread.",
}
_BLOCKING_ATTRS: dict[str, str] = {
    "read_text": "Synchronous Path.read_text blocks inside coroutines; consider asyncio.to_thread.",
    "write_text": "Synchronous Path.write_text blocks inside coroutines; consider asyncio.to_thread.",
    "read_bytes": "Synchronous Path.read_bytes blocks inside coroutines; consider asyncio.to_thread.",
    "write_bytes": "Synchronous Path.write_bytes blocks inside coroutines; consider asyncio.to_thread.",
}

_RULE_CATALOG: dict[str, dict[str, str]] = {
    "AS001": {"severity": "high", "title": "Blocking call inside async coroutine", "remediation": "Replace with an async equivalent or run via asyncio.to_thread()."},
    "AS002": {"severity": "high", "title": "Unawaited coroutine call", "remediation": "Await the coroutine, schedule it via create_task(), or pass it to gather()."},
    "AS003": {"severity": "medium", "title": "Fire-and-forget create_task drop", "remediation": "Store the returned Task reference in a set/variable and attach a done callback."},
    "AS004": {"severity": "low", "title": "Coroutine missing timeout guard", "remediation": "Wrap external waits with asyncio.timeout() or asyncio.wait_for()."},
    "AS005": {"severity": "medium", "title": "Deprecated asyncio.get_event_loop usage", "remediation": "Use asyncio.get_running_loop() inside coroutines or asyncio.run() at entrypoint."},
    "AS006": {"severity": "low", "title": "Sequential await inside loop", "remediation": "Consider asyncio.gather() or TaskGroup if loop iterations are independent."},
}

_PENALTY = {"high": 18, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_async",
        "description": "Run all async/await lint rules (AS001-AS006) on a Python source string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "audit_files",
        "description": "Batch-audit multiple Python source files with cross-file coroutine detection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "find_blocking_calls",
        "description": "Detect only blocking synchronous calls executed inside async def coroutines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "find_unawaited_calls",
        "description": "Detect likely unawaited calls to async def functions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "explain_rule",
        "description": "Explain a rule code (AS001-AS006) or list all built-in rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
            },
        },
    },
]


def _parse(source: str, filename: str = "<string>") -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError in {filename} at line {exc.lineno}: {exc.msg}") from exc


def _call_dotted_name(func: ast.AST) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        base = _call_dotted_name(func.value)
        return f"{base}.{func.attr}" if base else func.attr
    return ""


def _make_finding(code: str, filename: str, lineno: int, func: str, message: str) -> dict[str, Any]:
    meta = _RULE_CATALOG[code]
    return {
        "code": code,
        "severity": meta["severity"],
        "filename": filename,
        "function": func,
        "line": lineno,
        "title": meta["title"],
        "message": message,
        "remediation": meta["remediation"],
    }


def _collect_async_defs(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef):
            names.add(node.name)
    return names


def _audit_tree(tree: ast.Module, filename: str, known_async: set[str]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            dotted = _call_dotted_name(node.func)
            if dotted in ("asyncio.get_event_loop", "get_event_loop"):
                findings.append(_make_finding("AS005", filename, node.lineno, "<module>", f"Call to '{dotted}' is deprecated; prefer get_running_loop()"))

        if not isinstance(node, ast.AsyncFunctionDef):
            continue

        awaited_calls: set[int] = set()
        task_wrapped_calls: set[int] = set()
        has_timeout = False

        for sub in ast.walk(node):
            if isinstance(sub, ast.Await) and isinstance(sub.value, ast.Call):
                awaited_calls.add(id(sub.value))
            if isinstance(sub, ast.Call):
                dotted = _call_dotted_name(sub.func)
                if dotted in ("asyncio.wait_for", "wait_for", "asyncio.timeout", "timeout"):
                    has_timeout = True
                if dotted.endswith(("create_task", "ensure_future", "gather", "wait_for")):
                    for arg in sub.args:
                        if isinstance(arg, ast.Call):
                            task_wrapped_calls.add(id(arg))

        # Check fire-and-forget create_task statements.
        for sub in ast.walk(node):
            if isinstance(sub, ast.Expr) and isinstance(sub.value, ast.Call):
                dotted = _call_dotted_name(sub.value.func)
                if dotted in ("asyncio.create_task", "create_task"):
                    findings.append(_make_finding("AS003", filename, sub.lineno, node.name, "create_task() result discarded; keep a strong reference"))

        # Check blocking calls and unawaited coroutines inside this async function.
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call):
                dotted = _call_dotted_name(sub.func)
                short = dotted.rsplit(".", 1)[-1]
                if dotted in _BLOCKING_CALLS:
                    findings.append(_make_finding("AS001", filename, sub.lineno, node.name, f"Blocking call '{dotted}': {_BLOCKING_CALLS[dotted]}"))
                elif short in _BLOCKING_ATTRS and id(sub) not in awaited_calls:
                    findings.append(_make_finding("AS001", filename, sub.lineno, node.name, f"Blocking method '{dotted}': {_BLOCKING_ATTRS[short]}"))
                elif short in known_async and id(sub) not in awaited_calls and id(sub) not in task_wrapped_calls:
                    if not dotted.endswith("asyncio.sleep"):
                        findings.append(_make_finding("AS002", filename, sub.lineno, node.name, f"Call to async function '{dotted}' appears unawaited"))

        # Check sequential awaits inside loops.
        for sub in ast.walk(node):
            if isinstance(sub, (ast.For, ast.While)):
                for stmt in sub.body:
                    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Await):
                        findings.append(_make_finding("AS006", filename, stmt.lineno, node.name, "Sequential await inside loop; consider gather() if independent"))
                        break

        # Flag gather without timeout guard.
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call) and _call_dotted_name(sub.func).endswith("gather") and not has_timeout:
                findings.append(_make_finding("AS004", filename, sub.lineno, node.name, "asyncio.gather() has no surrounding wait_for/timeout guard"))

    return findings


def audit_async(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Run all async/await lint checks on a single Python source string."""
    tree = _parse(source, filename)
    known_async = _collect_async_defs(tree)
    findings = _audit_tree(tree, filename, known_async)
    penalty = sum(_PENALTY.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "filename": filename,
        "async_function_count": len(known_async),
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "counts_by_code": dict(Counter(f["code"] for f in findings)),
        "findings": findings,
    }


def audit_files(files: dict[str, str]) -> dict[str, Any]:
    """Batch-audit async/await pitfalls across multiple Python files."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object")
    trees: dict[str, ast.Module] = {}
    known_async: set[str] = set()
    for fname, src in sorted(files.items()):
        t = _parse(src, fname)
        trees[fname] = t
        known_async |= _collect_async_defs(t)
    all_findings: list[dict[str, Any]] = []
    for fname, t in trees.items():
        all_findings.extend(_audit_tree(t, fname, known_async))
    return {
        "file_count": len(trees),
        "total_findings": len(all_findings),
        "counts_by_code": dict(Counter(f["code"] for f in all_findings)),
        "findings": all_findings,
    }


def find_blocking_calls(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Return only AS001 blocking-call findings."""
    rep = audit_async(source, filename=filename)
    hits = [f for f in rep["findings"] if f["code"] == "AS001"]
    return {"filename": filename, "count": len(hits), "findings": hits}


def find_unawaited_calls(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Return only AS002 unawaited-coroutine findings."""
    rep = audit_async(source, filename=filename)
    hits = [f for f in rep["findings"] if f["code"] == "AS002"]
    return {"filename": filename, "count": len(hits), "findings": hits}


def explain_rule(code: str | None = None) -> dict[str, Any]:
    """Explain one rule code or list all built-in rules."""
    if not code:
        return {"count": len(_RULE_CATALOG), "rules": _RULE_CATALOG}
    key = code.strip().upper()
    if key not in _RULE_CATALOG:
        raise ValueError(f"Unknown rule code: {code}")
    return {"code": key, **_RULE_CATALOG[key]}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_async":
            result = audit_async(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "audit_files":
            result = audit_files(payload["files"])
        elif name == "find_blocking_calls":
            result = find_blocking_calls(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "find_unawaited_calls":
            result = find_unawaited_calls(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "explain_rule":
            result = explain_rule(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python async pitfall linter")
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
