"""Python AST Dead-Symbol & Unused-Import Auditor (dead-code-finder).

Pure Python 3.12 stdlib static analyzer using ast.parse only:
- Unused import detector (respecting __all__ and __future__ imports)
- Unreachable statement detector after return / raise / break / continue
- Unreferenced _private helper function and class detector
- Shadowed builtin/local variable warning checker
"""

from __future__ import annotations

import argparse
import ast
import json
from typing import Any

PLUGIN_ID = "superai-dead-code-finder"

_COMMON_BUILTINS = frozenset(
    {
        "id",
        "list",
        "dict",
        "set",
        "tuple",
        "str",
        "int",
        "float",
        "bool",
        "type",
        "object",
        "input",
        "sum",
        "min",
        "max",
        "len",
        "map",
        "filter",
        "format",
        "dir",
        "next",
        "open",
    }
)


def _parse_source(source: str, filename: str = "<input>") -> ast.Module:
    if not isinstance(source, str) or not source.strip():
        raise ValueError("'source' must be a non-empty Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error in '{filename}' at line {exc.lineno}: {exc.msg}") from exc


def _extract_dunder_all(tree: ast.Module) -> set[str]:
    exported: set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id == "__all__":
                    if isinstance(stmt.value, (ast.List, ast.Tuple, ast.Set)):
                        for elt in stmt.value.elts:
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                exported.add(elt.value)
    return exported


def _collect_loaded_names(tree: ast.AST) -> set[str]:
    loaded: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            loaded.add(node.id)
    return loaded


def find_unused_imports(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Find import bindings never loaded in module code or re-exported in __all__."""
    tree = _parse_source(source, filename=filename)
    loaded = _collect_loaded_names(tree)
    exported = _extract_dunder_all(tree)
    unused: list[dict[str, Any]] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                if bound not in loaded and bound not in exported:
                    unused.append(
                        {
                            "name": bound,
                            "import": alias.name,
                            "line": node.lineno,
                            "kind": "import",
                        }
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__":
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                if bound not in loaded and bound not in exported:
                    unused.append(
                        {
                            "name": bound,
                            "import": f"{node.module or ''}.{alias.name}".lstrip("."),
                            "line": node.lineno,
                            "kind": "from_import",
                        }
                    )

    unused.sort(key=lambda item: (item["line"], item["name"]))
    return {
        "filename": filename,
        "unused_count": len(unused),
        "unused_imports": unused,
    }


def _scan_stmt_list(stmts: list[ast.stmt], out: list[dict[str, Any]]) -> None:
    terminated_at: tuple[str, int] | None = None
    for stmt in stmts:
        if terminated_at is not None:
            out.append(
                {
                    "line": stmt.lineno,
                    "statement": type(stmt).__name__,
                    "after_kind": terminated_at[0],
                    "after_line": terminated_at[1],
                }
            )
            continue
        if isinstance(stmt, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
            terminated_at = (type(stmt).__name__.lower(), stmt.lineno)
        else:
            for field_name in ("body", "orelse", "finalbody"):
                child_body = getattr(stmt, field_name, None)
                if isinstance(child_body, list):
                    _scan_stmt_list(child_body, out)
            if isinstance(stmt, ast.Try):
                for handler in stmt.handlers:
                    _scan_stmt_list(handler.body, out)


def find_unreachable_code(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Find statements placed immediately after return, raise, break, or continue."""
    tree = _parse_source(source, filename=filename)
    findings: list[dict[str, Any]] = []
    _scan_stmt_list(tree.body, findings)
    findings.sort(key=lambda item: item["line"])
    return {
        "filename": filename,
        "unreachable_count": len(findings),
        "unreachable": findings,
    }


def find_dead_private_symbols(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Identify top-level _private functions and classes with zero references."""
    tree = _parse_source(source, filename=filename)
    loaded = _collect_loaded_names(tree)
    exported = _extract_dunder_all(tree)
    dead: list[dict[str, Any]] = []

    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = stmt.name
            if not name.startswith("_") or (name.startswith("__") and name.endswith("__")):
                continue
            if name not in loaded and name not in exported:
                dead.append(
                    {
                        "name": name,
                        "kind": "class" if isinstance(stmt, ast.ClassDef) else "function",
                        "line": stmt.lineno,
                    }
                )
    return {
        "filename": filename,
        "dead_count": len(dead),
        "dead_symbols": dead,
    }


def _find_shadowed_locals(tree: ast.Module) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        seen_in_fn: set[str] = set()
        for arg in list(node.args.args) + list(node.args.kwonlyargs):
            if arg.arg in _COMMON_BUILTINS and arg.arg not in seen_in_fn:
                seen_in_fn.add(arg.arg)
                warnings.append(
                    {
                        "function": node.name,
                        "variable": arg.arg,
                        "line": node.lineno,
                        "reason": f"Parameter '{arg.arg}' shadows Python builtin.",
                    }
                )
        for sub in ast.walk(node):
            if isinstance(sub, ast.Assign):
                for tgt in sub.targets:
                    if isinstance(tgt, ast.Name) and tgt.id in _COMMON_BUILTINS and tgt.id not in seen_in_fn:
                        seen_in_fn.add(tgt.id)
                        warnings.append(
                            {
                                "function": node.name,
                                "variable": tgt.id,
                                "line": sub.lineno,
                                "reason": f"Local variable '{tgt.id}' shadows Python builtin.",
                            }
                        )
    warnings.sort(key=lambda item: (item["line"], item["variable"]))
    return warnings


def audit_dead_code(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Run all dead-code, unused-import, unreachable, and shadowing checks."""
    tree = _parse_source(source, filename=filename)
    unused = find_unused_imports(source, filename=filename)
    unreachable = find_unreachable_code(source, filename=filename)
    dead_priv = find_dead_private_symbols(source, filename=filename)
    shadowed = _find_shadowed_locals(tree)

    total_issues = (
        unused["unused_count"]
        + unreachable["unreachable_count"]
        + dead_priv["dead_count"]
        + len(shadowed)
    )
    clean = total_issues == 0
    return {
        "filename": filename,
        "clean": clean,
        "total_issues": total_issues,
        "unused_imports": unused["unused_imports"],
        "unreachable_code": unreachable["unreachable"],
        "dead_private_symbols": dead_priv["dead_symbols"],
        "shadowed_builtins": shadowed,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "find_unused_imports",
        "description": "Detect unused Python import bindings while honoring __all__ and __future__.",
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
        "name": "find_unreachable_code",
        "description": "Detect statements placed after return, raise, break, or continue.",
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
        "name": "find_dead_private_symbols",
        "description": "Detect unreferenced top-level _private functions and classes.",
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
        "name": "audit_dead_code",
        "description": "Combined audit for unused imports, unreachable code, dead privates, and shadowed builtins.",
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
    if name == "find_unused_imports":
        return find_unused_imports(source=args["source"], filename=filename)
    if name == "find_unreachable_code":
        return find_unreachable_code(source=args["source"], filename=filename)
    if name == "find_dead_private_symbols":
        return find_dead_private_symbols(source=args["source"], filename=filename)
    if name == "audit_dead_code":
        return audit_dead_code(source=args["source"], filename=filename)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Python AST Dead-Symbol & Unused-Import Auditor MCP plugin")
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
