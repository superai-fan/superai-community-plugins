"""Pure-stdlib multi-file Python AST dead-code, unreachable, and shadowing auditor."""

from __future__ import annotations

import argparse
import ast
import builtins
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-dead-code-py-audit"

_BUILTIN_NAMES: frozenset[str] = frozenset(dir(builtins)) - {
    "__name__", "__doc__", "__package__", "__loader__", "__spec__", "__build_class__", "__import__",
}
_TERMINATORS = (ast.Return, ast.Raise, ast.Break, ast.Continue)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_dead_code",
        "description": "Audit a single Python source string for unused private symbols, locals, args, unreachable code, shadowed builtins, and empty stubs.",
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
        "description": "Audit multiple Python sources together so cross-file references are respected.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object", "description": "Mapping of filename to Python source text."},
            },
            "required": ["files"],
        },
    },
    {
        "name": "find_unreachable",
        "description": "Detect unreachable statements placed after return, raise, break, or continue.",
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
        "name": "find_shadowed_builtins",
        "description": "Detect parameters, local/module variables, or functions shadowing Python builtins.",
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
        "name": "find_empty_stubs",
        "description": "Locate empty function, method, or class definitions containing only pass, ellipsis, or a docstring.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["source"],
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


def _is_private_symbol(name: str) -> bool:
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def _extract_loaded_names(tree: ast.Module) -> set[str]:
    loaded: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            loaded.add(node.id)
        elif isinstance(node, ast.Attribute):
            loaded.add(node.attr)
    return loaded


def _find_unreachable_in_tree(tree: ast.Module, filename: str) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []

    def walk_block(stmts: list[ast.stmt]) -> None:
        terminated_by: str | None = None
        for stmt in stmts:
            if terminated_by is not None:
                hits.append({
                    "kind": "unreachable_code",
                    "filename": filename,
                    "lineno": stmt.lineno,
                    "severity": "medium",
                    "message": f"Statement after '{terminated_by}' at line {stmt.lineno} is unreachable",
                })
                terminated_by = None
            if isinstance(stmt, _TERMINATORS):
                terminated_by = type(stmt).__name__.lower()
            if isinstance(stmt, ast.If):
                walk_block(stmt.body)
                walk_block(stmt.orelse)
            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                walk_block(stmt.body)
                walk_block(stmt.orelse)
            elif isinstance(stmt, ast.Try):
                walk_block(stmt.body)
                for h in stmt.handlers:
                    walk_block(h.body)
                walk_block(stmt.orelse)
                walk_block(stmt.finalbody)
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.With, ast.AsyncWith)):
                walk_block(stmt.body)
            elif isinstance(stmt, ast.Match):
                for case in stmt.cases:
                    walk_block(case.body)

    walk_block(tree.body)
    return hits


def _find_shadowed_in_tree(tree: ast.Module, filename: str) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []

    def check(name: str, lineno: int, role: str) -> None:
        if name in _BUILTIN_NAMES and not name.startswith("_"):
            hits.append({
                "kind": "shadowed_builtin",
                "filename": filename,
                "name": name,
                "role": role,
                "lineno": lineno,
                "severity": "low",
                "message": f"{role} '{name}' shadows Python builtin at line {lineno}",
            })

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            check(node.name, node.lineno, "function")
            for arg in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs):
                check(arg.arg, arg.lineno, "parameter")
        elif isinstance(node, ast.ClassDef):
            check(node.name, node.lineno, "class")
        elif isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    check(tgt.id, tgt.lineno, "variable")
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            check(node.target.id, node.target.lineno, "variable")
    return hits


def _is_empty_body(stmts: list[ast.stmt]) -> bool:
    idx = 0
    if stmts and isinstance(stmts[0], ast.Expr) and isinstance(stmts[0].value, ast.Constant) and isinstance(stmts[0].value.value, str):
        idx = 1
    rem = stmts[idx:]
    if not rem:
        return True
    if len(rem) == 1:
        only = rem[0]
        if isinstance(only, ast.Pass):
            return True
        if isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant) and only.value.value is Ellipsis:
            return True
    return False


def _find_stubs_in_tree(tree: ast.Module, filename: str) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            decs = [ast.unparse(d) for d in node.decorator_list]
            if any("abstractmethod" in d or "overload" in d for d in decs):
                continue
            if _is_empty_body(node.body):
                hits.append({
                    "kind": "empty_stub",
                    "filename": filename,
                    "name": node.name,
                    "lineno": node.lineno,
                    "severity": "low",
                    "message": f"Empty stub function '{node.name}' at line {node.lineno}",
                })
        elif isinstance(node, ast.ClassDef) and _is_empty_body(node.body):
            bases = [ast.unparse(b) for b in node.bases]
            if any(b.endswith("Error") or b.endswith("Exception") or b == "Protocol" for b in bases):
                continue
            hits.append({
                "kind": "empty_stub",
                "filename": filename,
                "name": node.name,
                "lineno": node.lineno,
                "severity": "low",
                "message": f"Empty stub class '{node.name}' at line {node.lineno}",
            })
    return hits


def _find_unused_locals_and_args(tree: ast.Module, filename: str) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []

    def inspect_fn(fn: ast.FunctionDef | ast.AsyncFunctionDef, is_method: bool) -> None:
        if _is_empty_body(fn.body):
            return
        loaded: set[str] = set()
        stored: dict[str, int] = {}
        for child in ast.walk(fn):
            if isinstance(child, ast.Name):
                if isinstance(child.ctx, ast.Load):
                    loaded.add(child.id)
                elif isinstance(child.ctx, ast.Store) and child is not None:
                    stored.setdefault(child.id, child.lineno)

        params = list(fn.args.posonlyargs) + list(fn.args.args) + list(fn.args.kwonlyargs)
        for idx, arg in enumerate(params):
            if arg.arg.startswith("_"):
                continue
            if is_method and idx == 0 and arg.arg in ("self", "cls"):
                continue
            if arg.arg not in loaded:
                hits.append({
                    "kind": "unused_argument",
                    "filename": filename,
                    "function": fn.name,
                    "name": arg.arg,
                    "lineno": arg.lineno,
                    "severity": "low",
                    "message": f"Unused parameter '{arg.arg}' in '{fn.name}'",
                })

        param_names = {p.arg for p in params}
        for var, lineno in sorted(stored.items(), key=lambda kv: kv[1]):
            if var.startswith("_") or var in param_names:
                continue
            if var not in loaded:
                hits.append({
                    "kind": "unused_local",
                    "filename": filename,
                    "function": fn.name,
                    "name": var,
                    "lineno": lineno,
                    "severity": "low",
                    "message": f"Unused local variable '{var}' in '{fn.name}'",
                })

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            inspect_fn(node, False)
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    inspect_fn(item, True)
    return hits


def _collect_private_defs(tree: ast.Module, filename: str) -> list[dict[str, Any]]:
    defs: list[dict[str, Any]] = []
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_private_symbol(stmt.name):
            defs.append({"kind": "unused_private_function", "filename": filename, "name": stmt.name, "lineno": stmt.lineno})
        elif isinstance(stmt, ast.ClassDef) and _is_private_symbol(stmt.name):
            defs.append({"kind": "unused_private_class", "filename": filename, "name": stmt.name, "lineno": stmt.lineno})
        elif isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name) and _is_private_symbol(tgt.id):
                    defs.append({"kind": "unused_private_variable", "filename": filename, "name": tgt.id, "lineno": tgt.lineno})
    return defs


def find_unreachable(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Find unreachable statements placed after return/raise/break/continue."""
    tree = _parse(source, filename)
    hits = _find_unreachable_in_tree(tree, filename)
    return {"filename": filename, "count": len(hits), "findings": hits}


def find_shadowed_builtins(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Find names shadowing Python builtins."""
    tree = _parse(source, filename)
    hits = _find_shadowed_in_tree(tree, filename)
    return {"filename": filename, "count": len(hits), "findings": hits}


def find_empty_stubs(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Find empty function/class stubs containing only pass, ellipsis, or docstring."""
    tree = _parse(source, filename)
    hits = _find_stubs_in_tree(tree, filename)
    return {"filename": filename, "count": len(hits), "findings": hits}


def audit_dead_code(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Run full dead-code audit on a single Python source string."""
    return audit_files({filename: source})


def audit_files(files: dict[str, str]) -> dict[str, Any]:
    """Run cross-file AST dead-code audit across a mapping of filename -> source."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object mapping filename to source")

    trees: dict[str, ast.Module] = {}
    all_loaded: set[str] = set()
    private_defs: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []

    for fname, src in sorted(files.items()):
        if not isinstance(fname, str) or not isinstance(src, str):
            raise ValueError("Each entry in files must map string filename to string source")
        tree = _parse(src, fname)
        trees[fname] = tree
        all_loaded |= _extract_loaded_names(tree)
        private_defs.extend(_collect_private_defs(tree, fname))
        findings.extend(_find_unreachable_in_tree(tree, fname))
        findings.extend(_find_shadowed_in_tree(tree, fname))
        findings.extend(_find_stubs_in_tree(tree, fname))
        findings.extend(_find_unused_locals_and_args(tree, fname))

    for pdef in private_defs:
        if pdef["name"] not in all_loaded:
            findings.append({
                "kind": pdef["kind"],
                "filename": pdef["filename"],
                "name": pdef["name"],
                "lineno": pdef["lineno"],
                "severity": "medium",
                "message": f"Private symbol '{pdef['name']}' is never referenced",
            })

    by_kind = dict(Counter(f["kind"] for f in findings))
    return {
        "file_count": len(trees),
        "finding_count": len(findings),
        "counts_by_kind": by_kind,
        "findings": findings,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_dead_code":
            result = audit_dead_code(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "audit_files":
            result = audit_files(payload["files"])
        elif name == "find_unreachable":
            result = find_unreachable(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "find_shadowed_builtins":
            result = find_shadowed_builtins(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "find_empty_stubs":
            result = find_empty_stubs(payload["source"], filename=str(payload.get("filename", "<string>")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python dead-code auditor")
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
