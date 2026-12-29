"""Python Type-Annotation Coverage AST Auditor (py-typing-auditor).

Pure Python 3.12 stdlib static analyzer using ast.parse only:
- Parameter and return type-annotation coverage calculator
- Explicit Any overuse and bare generic container detector
- Multi-module strictness grader (A..F) checking __future__ annotations
- Threshold-gated Markdown typing audit report renderer
"""

from __future__ import annotations

import argparse
import ast
import json
from typing import Any

PLUGIN_ID = "superai-py-typing-auditor"

_BARE_GENERICS = frozenset({"list", "dict", "set", "tuple", "List", "Dict", "Set", "Tuple"})


def _parse_source(source: str, filename: str = "<input>") -> ast.Module:
    if not isinstance(source, str) or not source.strip():
        raise ValueError("'source' must be a non-empty Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error in '{filename}' at line {exc.lineno}: {exc.msg}") from exc


def _has_future_annotations(tree: ast.Module) -> bool:
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__":
            if any(alias.name == "annotations" for alias in stmt.names):
                return True
    return False


def _strictness_grade(coverage_pct: float, any_count: int) -> str:
    penalty = min(15.0, any_count * 3.0)
    adjusted = max(0.0, coverage_pct - penalty)
    if adjusted >= 95.0:
        return "A"
    if adjusted >= 85.0:
        return "B"
    if adjusted >= 70.0:
        return "C"
    if adjusted >= 50.0:
        return "D"
    return "F"


def _collect_callables(tree: ast.Module) -> list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    found: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, f"{prefix}{child.name}.")
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found.append((f"{prefix}{child.name}", child))

    visit(tree, "")
    return found


def audit_typing_coverage(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Calculate parameter, return, and combined type-annotation coverage for a module."""
    tree = _parse_source(source, filename=filename)
    callables = _collect_callables(tree)
    total_params = 0
    typed_params = 0
    total_returns = len(callables)
    typed_returns = 0
    untyped_functions: list[dict[str, Any]] = []

    for qualname, fn in callables:
        args = fn.args
        all_args = list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs)
        if all_args and all_args[0].arg in {"self", "cls"}:
            all_args = all_args[1:]
        if args.vararg is not None:
            all_args.append(args.vararg)
        if args.kwarg is not None:
            all_args.append(args.kwarg)

        missing_p: list[str] = []
        for a in all_args:
            total_params += 1
            if a.annotation is not None:
                typed_params += 1
            else:
                missing_p.append(a.arg)

        has_ret = fn.returns is not None
        if has_ret:
            typed_returns += 1

        if missing_p or not has_ret:
            untyped_functions.append(
                {
                    "symbol": qualname,
                    "line": fn.lineno,
                    "missing_params": missing_p,
                    "missing_return": not has_ret,
                }
            )

    param_pct = round((typed_params / total_params) * 100.0, 1) if total_params else 100.0
    ret_pct = round((typed_returns / total_returns) * 100.0, 1) if total_returns else 100.0
    total_slots = total_params + total_returns
    typed_slots = typed_params + typed_returns
    combined_pct = round((typed_slots / total_slots) * 100.0, 1) if total_slots else 100.0

    any_info = detect_any_usage(source, filename=filename)
    grade = _strictness_grade(combined_pct, any_info["any_count"])
    return {
        "filename": filename,
        "has_future_annotations": _has_future_annotations(tree),
        "callable_count": len(callables),
        "param_coverage_pct": param_pct,
        "return_coverage_pct": ret_pct,
        "combined_coverage_pct": combined_pct,
        "any_count": any_info["any_count"],
        "bare_generic_count": any_info["bare_generic_count"],
        "strictness_grade": grade,
        "untyped_functions": untyped_functions,
    }


def _scan_annotation_node(node: ast.AST, any_hits: list[dict[str, Any]], bare_hits: list[dict[str, Any]]) -> None:
    if isinstance(node, ast.Name):
        if node.id == "Any":
            any_hits.append({"line": getattr(node, "lineno", 0), "expr": "Any"})
        elif node.id in _BARE_GENERICS:
            bare_hits.append({"line": getattr(node, "lineno", 0), "expr": node.id})
        return
    if isinstance(node, ast.Attribute):
        if node.attr == "Any":
            any_hits.append({"line": getattr(node, "lineno", 0), "expr": ast.unparse(node)})
        return
    if isinstance(node, ast.Subscript):
        for elt in ast.iter_child_nodes(node.slice):
            _scan_annotation_node(elt, any_hits, bare_hits)
        if not list(ast.iter_child_nodes(node.slice)):
            _scan_annotation_node(node.slice, any_hits, bare_hits)
        return
    for child in ast.iter_child_nodes(node):
        _scan_annotation_node(child, any_hits, bare_hits)


def detect_any_usage(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Find explicit Any annotations and unparameterized bare generic containers."""
    tree = _parse_source(source, filename=filename)
    any_hits: list[dict[str, Any]] = []
    bare_hits: list[dict[str, Any]] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            _scan_annotation_node(node.annotation, any_hits, bare_hits)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns is not None:
            _scan_annotation_node(node.returns, any_hits, bare_hits)
        elif isinstance(node, ast.AnnAssign) and node.annotation is not None:
            _scan_annotation_node(node.annotation, any_hits, bare_hits)

    return {
        "filename": filename,
        "any_count": len(any_hits),
        "bare_generic_count": len(bare_hits),
        "any_locations": any_hits,
        "bare_generics": bare_hits,
    }


def audit_modules_strictness(modules: dict[str, str]) -> dict[str, Any]:
    """Grade multiple Python modules and rank lowest-coverage files first."""
    if not isinstance(modules, dict) or not modules:
        raise ValueError("'modules' must be a non-empty mapping of path -> Python source.")

    reports = [audit_typing_coverage(src, filename=path) for path, src in sorted(modules.items())]
    reports.sort(key=lambda r: (r["combined_coverage_pct"], -r["any_count"], r["filename"]))
    avg_cov = round(sum(r["combined_coverage_pct"] for r in reports) / len(reports), 1)
    total_any = sum(r["any_count"] for r in reports)
    return {
        "module_count": len(reports),
        "average_coverage_pct": avg_cov,
        "total_any_count": total_any,
        "overall_grade": _strictness_grade(avg_cov, total_any // max(1, len(reports))),
        "modules": reports,
    }


def render_typing_report(
    modules: dict[str, str],
    min_coverage_pct: float = 80.0,
) -> dict[str, Any]:
    """Render a Markdown typing coverage and strictness audit report."""
    summary = audit_modules_strictness(modules)
    passed = summary["average_coverage_pct"] >= min_coverage_pct

    lines = [
        "## Python Typing Audit Report",
        "",
        f"- **Status**: `{'PASS' if passed else 'FAIL'}` (target >= {min_coverage_pct}%)",
        f"- **Average Coverage**: `{summary['average_coverage_pct']}%` (overall grade `{summary['overall_grade']}`)",
        f"- **Total Explicit `Any`**: {summary['total_any_count']}",
        "",
        "### Module Breakdown",
    ]
    for mod in summary["modules"]:
        lines.append(
            f"- `{mod['filename']}`: `{mod['combined_coverage_pct']}%` (grade `{mod['strictness_grade']}`, Any={mod['any_count']}, bare_generics={mod['bare_generic_count']})"
        )

    return {
        "passed": passed,
        "summary": summary,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_typing_coverage",
        "description": "Compute parameter, return, and combined type-annotation coverage for a Python module.",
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
        "name": "detect_any_usage",
        "description": "Count explicit Any annotations and bare generic containers via Python AST.",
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
        "name": "audit_modules_strictness",
        "description": "Grade multiple Python modules (A..F) and rank worst-covered modules first.",
        "inputSchema": {
            "type": "object",
            "properties": {"modules": {"type": "object"}},
            "required": ["modules"],
        },
    },
    {
        "name": "render_typing_report",
        "description": "Render a Markdown typing-coverage and strictness report with pass/fail threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "modules": {"type": "object"},
                "min_coverage_pct": {"type": "number", "default": 80.0},
            },
            "required": ["modules"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "audit_typing_coverage":
        return audit_typing_coverage(source=args["source"], filename=str(args.get("filename", "<input>")))
    if name == "detect_any_usage":
        return detect_any_usage(source=args["source"], filename=str(args.get("filename", "<input>")))
    if name == "audit_modules_strictness":
        return audit_modules_strictness(modules=args["modules"])
    if name == "render_typing_report":
        return render_typing_report(
            modules=args["modules"],
            min_coverage_pct=float(args.get("min_coverage_pct", 80.0)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Python Type-Annotation Coverage AST Auditor MCP plugin")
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
