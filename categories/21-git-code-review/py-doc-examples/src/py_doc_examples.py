"""Static Python docstring doctest and fenced-example linter using ast.parse only."""

from __future__ import annotations

import argparse
import ast
import builtins
import json
import re
import sys
import textwrap
from typing import Any

PLUGIN_ID = "superai-py-doc-examples"

BUILTIN_NAMES = set(dir(builtins))
FENCE_PATTERN = r"```(?:python|py|python3)?[ \t]*\n(.*?)```"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_doc_examples",
        "description": "Extract >>> doctest blocks and fenced Python code blocks from module, class, and function docstrings.",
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
        "name": "lint_doc_examples",
        "description": "Statically AST-parse docstring examples for syntax errors and unresolved symbol references.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "extra_allowed_symbols": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["source"],
        },
    },
    {
        "name": "check_example_coverage",
        "description": "Check which public functions and classes provide docstring examples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "include_methods": {"type": "boolean"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "render_doc_example_report",
        "description": "Render a Markdown audit report of docstring example syntax, symbols, and coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "extra_allowed_symbols": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["source"],
        },
    },
]


def _parse_module(source: str, filename: str = "<string>") -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("'source' must be a Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Module source syntax error at line {exc.lineno}: {exc.msg}") from exc


def _collect_defined_symbols(tree: ast.Module) -> set[str]:
    symbols: set[str] = set(BUILTIN_NAMES)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols.add(node.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                symbols.add((alias.asname or alias.name.split(".")[0]))
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    symbols.add(alias.asname or alias.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    symbols.add(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            symbols.add(node.target.id)
    return symbols


def _extract_doctests(docstring: str) -> list[dict[str, Any]]:
    examples: list[dict[str, Any]] = []
    lines = docstring.splitlines()
    idx = 0
    while idx < len(lines):
        stripped = lines[idx].lstrip()
        if stripped.startswith(">>> ") or stripped == ">>>":
            start_line = idx + 1
            code_lines = [stripped[4:] if stripped.startswith(">>> ") else ""]
            idx += 1
            while idx < len(lines):
                cont = lines[idx].lstrip()
                if cont.startswith("... ") or cont == "...":
                    code_lines.append(cont[4:] if cont.startswith("... ") else "")
                    idx += 1
                else:
                    break
            expected_lines: list[str] = []
            while idx < len(lines):
                nxt = lines[idx].strip()
                if not nxt or nxt.startswith(">>>"):
                    break
                expected_lines.append(lines[idx].strip())
                idx += 1
            examples.append(
                {
                    "kind": "doctest",
                    "doc_line": start_line,
                    "code": "\n".join(code_lines).rstrip(),
                    "expected": "\n".join(expected_lines).strip(),
                }
            )
            continue
        idx += 1
    return examples


def _extract_fenced(docstring: str) -> list[dict[str, Any]]:
    examples: list[dict[str, Any]] = []
    for match in re.finditer(FENCE_PATTERN, docstring, re.DOTALL | re.IGNORECASE):
        code = textwrap.dedent(match.group(1)).strip("\n")
        if not code.strip():
            continue
        line_no = docstring.count("\n", 0, match.start()) + 1
        examples.append(
            {
                "kind": "fenced",
                "doc_line": line_no,
                "code": code,
                "expected": "",
            }
        )
    return examples


def _iter_documented_nodes(tree: ast.Module) -> list[tuple[str, str, int, str]]:
    items: list[tuple[str, str, int, str]] = []
    mod_doc = ast.get_docstring(tree)
    if mod_doc:
        items.append(("<module>", "module", 1, mod_doc))
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node)
            if doc:
                items.append((node.name, "function", node.lineno, doc))
        elif isinstance(node, ast.ClassDef):
            doc = ast.get_docstring(node)
            if doc:
                items.append((node.name, "class", node.lineno, doc))
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    mdoc = ast.get_docstring(child)
                    if mdoc:
                        items.append((f"{node.name}.{child.name}", "method", child.lineno, mdoc))
    return items


def extract_doc_examples(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Extract all doctest and fenced Python examples from docstrings in source."""
    tree = _parse_module(source, filename=filename)
    extracted: list[dict[str, Any]] = []
    for owner, owner_kind, line_no, doc in _iter_documented_nodes(tree):
        for ex in _extract_doctests(doc) + _extract_fenced(doc):
            extracted.append(
                {
                    "owner": owner,
                    "owner_kind": owner_kind,
                    "owner_line": line_no,
                    **ex,
                }
            )
    return {
        "filename": filename,
        "example_count": len(extracted),
        "doctest_count": sum(1 for e in extracted if e["kind"] == "doctest"),
        "fenced_count": sum(1 for e in extracted if e["kind"] == "fenced"),
        "examples": extracted,
    }


def _collect_local_bindings(ex_tree: ast.Module) -> set[str]:
    bound: set[str] = set()
    for node in ast.walk(ex_tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for arg in node.args.args + node.args.kwonlyargs + node.args.posonlyargs:
                    bound.add(arg.arg)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                bound.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    bound.add(alias.asname or alias.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            bound.add(node.id)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        elif isinstance(node, ast.comprehension):
            for target in ast.walk(node.target):
                if isinstance(target, ast.Name):
                    bound.add(target.id)
    return bound


def _find_undefined_names(ex_tree: ast.Module, known_symbols: set[str]) -> list[str]:
    local_bound = _collect_local_bindings(ex_tree)
    allowed = known_symbols | local_bound
    undefined: set[str] = set()
    for node in ast.walk(ex_tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id not in allowed:
                undefined.add(node.id)
    return sorted(undefined)


def lint_doc_examples(
    source: str,
    filename: str = "<string>",
    extra_allowed_symbols: list[str] | None = None,
) -> dict[str, Any]:
    """AST-parse extracted examples to detect syntax errors and unresolved symbol references."""
    tree = _parse_module(source, filename=filename)
    extracted = extract_doc_examples(source, filename=filename)
    known = _collect_defined_symbols(tree)
    if extra_allowed_symbols:
        known |= {str(s).strip() for s in extra_allowed_symbols if str(s).strip()}

    findings: list[dict[str, Any]] = []
    # Track cumulative bindings inside a single owner's doctest sequence.
    owner_session_bindings: dict[str, set[str]] = {}
    syntax_errors = 0
    symbol_issues = 0

    for ex in extracted["examples"]:
        owner = ex["owner"]
        session_set = owner_session_bindings.setdefault(owner, set())
        code = ex["code"]
        if not code.strip():
            continue
        try:
            ex_tree = ast.parse(code, filename=f"{filename}:{owner}")
        except SyntaxError as exc:
            syntax_errors += 1
            findings.append(
                {
                    "owner": owner,
                    "kind": ex["kind"],
                    "doc_line": ex["doc_line"],
                    "severity": "error",
                    "rule": "syntax_error",
                    "message": f"SyntaxError at snippet line {exc.lineno}: {exc.msg}",
                    "snippet": code,
                }
            )
            continue

        undefined = _find_undefined_names(ex_tree, known | session_set)
        if ex["kind"] == "doctest":
            session_set |= _collect_local_bindings(ex_tree)
        if undefined:
            symbol_issues += len(undefined)
            findings.append(
                {
                    "owner": owner,
                    "kind": ex["kind"],
                    "doc_line": ex["doc_line"],
                    "severity": "warning",
                    "rule": "unresolved_symbol",
                    "symbols": undefined,
                    "message": "Unresolved symbol(s) in example: " + ", ".join(undefined),
                    "snippet": code,
                }
            )

    return {
        "filename": filename,
        "example_count": extracted["example_count"],
        "syntax_error_count": syntax_errors,
        "unresolved_symbol_count": symbol_issues,
        "passed": syntax_errors == 0 and symbol_issues == 0,
        "findings": findings,
    }


def check_example_coverage(source: str, include_methods: bool = False) -> dict[str, Any]:
    """Measure what fraction of public symbols have at least one docstring example."""
    tree = _parse_module(source)
    targets: list[tuple[str, str]] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            targets.append((node.name, ast.get_docstring(node) or ""))
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            targets.append((node.name, ast.get_docstring(node) or ""))
            if include_methods:
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and not child.name.startswith("_"):
                        targets.append((f"{node.name}.{child.name}", ast.get_docstring(child) or ""))

    covered: list[str] = []
    missing: list[str] = []
    for name, doc in targets:
        if doc and (_extract_doctests(doc) or _extract_fenced(doc)):
            covered.append(name)
        else:
            missing.append(name)

    total = len(targets)
    pct = round((len(covered) / total) * 100.0, 1) if total else 100.0
    return {
        "total_public_symbols": total,
        "covered_count": len(covered),
        "missing_count": len(missing),
        "coverage_pct": pct,
        "covered_symbols": covered,
        "missing_symbols": missing,
    }


def render_doc_example_report(
    source: str,
    filename: str = "<string>",
    extra_allowed_symbols: list[str] | None = None,
) -> dict[str, Any]:
    """Render a Markdown audit report combining lint findings and coverage."""
    lint = lint_doc_examples(source, filename=filename, extra_allowed_symbols=extra_allowed_symbols)
    cov = check_example_coverage(source, include_methods=True)

    lines = [
        f"# Docstring Example Report: {filename}",
        "",
        f"- Examples scanned: **{lint['example_count']}**",
        f"- Syntax errors: **{lint['syntax_error_count']}**",
        f"- Unresolved symbols: **{lint['unresolved_symbol_count']}**",
        f"- Public symbol coverage: **{cov['coverage_pct']}%** ({cov['covered_count']}/{cov['total_public_symbols']})",
        "",
    ]

    if lint["findings"]:
        lines.append("## Findings / 问题明细")
        lines.append("")
        lines.append("| Owner | Severity | Rule | Message |")
        lines.append("| --- | --- | --- | --- |")
        for item in lint["findings"]:
            lines.append(f"| `{item['owner']}` | {item['severity']} | {item['rule']} | {item['message']} |")
        lines.append("")
    else:
        lines.append("## Findings / 问题明细")
        lines.append("")
        lines.append("All extracted docstring examples parsed cleanly.")
        lines.append("")

    if cov["missing_symbols"]:
        lines.append("## Missing Examples / 缺失示例符号")
        lines.append("")
        lines.append(", ".join(f"`{s}`" for s in cov["missing_symbols"]))

    return {
        "filename": filename,
        "passed": lint["passed"],
        "coverage_pct": cov["coverage_pct"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for py-doc-examples."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "extract_doc_examples":
        return extract_doc_examples(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
        )
    if name == "lint_doc_examples":
        return lint_doc_examples(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            extra_allowed_symbols=args.get("extra_allowed_symbols"),
        )
    if name == "check_example_coverage":
        return check_example_coverage(
            source=args.get("source", ""),
            include_methods=bool(args.get("include_methods", False)),
        )
    if name == "render_doc_example_report":
        return render_doc_example_report(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            extra_allowed_symbols=args.get("extra_allowed_symbols"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="py_doc_examples", description="Python docstring example linter CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
