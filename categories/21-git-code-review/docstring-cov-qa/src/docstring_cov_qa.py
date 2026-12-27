"""Python Public API Docstring Coverage Auditor (docstring-cov-qa).

Pure Python 3.12 stdlib static analyzer using ast.parse only:
- Module, class, function, and method docstring coverage calculation
- Google-style Args/Returns parity verification against signatures
- Starter docstring stub generator for undocumented symbols
- Threshold-gated Markdown docstring report builder
"""

from __future__ import annotations

import argparse
import ast
import json
import re
from typing import Any

PLUGIN_ID = "superai-docstring-cov-qa"


def _parse_source(source: str, filename: str = "<input>") -> ast.Module:
    if not isinstance(source, str) or not source.strip():
        raise ValueError("'source' must be a non-empty Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error in '{filename}' at line {exc.lineno}: {exc.msg}") from exc


def _func_params(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    names = [a.arg for a in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)]
    if names and names[0] in {"self", "cls"}:
        names = names[1:]
    if node.args.vararg is not None:
        names.append(node.args.vararg.arg)
    if node.args.kwarg is not None:
        names.append(node.args.kwarg.arg)
    return names


def _returns_value(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    if node.returns is not None:
        unparsed = ast.unparse(node.returns).strip()
        if unparsed == "None":
            return False
        return True
    for child in ast.walk(node):
        if isinstance(child, ast.Return) and child.value is not None:
            return True
    return False


def _parse_google_sections(doc: str) -> tuple[list[str], bool]:
    lines = doc.replace("\r\n", "\n").split("\n")
    documented_args: list[str] = []
    has_returns = False
    section: str | None = None

    for line in lines:
        stripped = line.strip()
        if stripped in {"Args:", "Arguments:", "Parameters:"}:
            section = "args"
            continue
        if stripped in {"Returns:", "Yields:"}:
            section = "returns"
            has_returns = True
            continue
        if re.fullmatch(r"[A-Z][A-Za-z ]+[:]", stripped):
            section = None
            continue
        if section == "args" and stripped:
            m = re.match(r"^([*]{0,2}[A-Za-z_][A-Za-z0-9_]*)\s*(?:\([^)]*\))?[:]", stripped)
            if m and not line.startswith((" " * 6, "\t\t")):
                arg_name = m.group(1).lstrip("*")
                if arg_name not in documented_args:
                    documented_args.append(arg_name)
    return documented_args, has_returns


def _collect_targets(tree: ast.Module, include_private: bool = False) -> list[dict[str, Any]]:
    targets: list[dict[str, Any]] = [
        {
            "symbol": "<module>",
            "kind": "module",
            "line": 1,
            "doc": ast.get_docstring(tree) or "",
            "node": tree,
        }
    ]
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not include_private and stmt.name.startswith("_"):
                continue
            targets.append(
                {
                    "symbol": stmt.name,
                    "kind": "function",
                    "line": stmt.lineno,
                    "doc": ast.get_docstring(stmt) or "",
                    "node": stmt,
                }
            )
        elif isinstance(stmt, ast.ClassDef):
            if not include_private and stmt.name.startswith("_"):
                continue
            targets.append(
                {
                    "symbol": stmt.name,
                    "kind": "class",
                    "line": stmt.lineno,
                    "doc": ast.get_docstring(stmt) or "",
                    "node": stmt,
                }
            )
            for member in stmt.body:
                if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if not include_private and member.name.startswith("_"):
                        continue
                    targets.append(
                        {
                            "symbol": f"{stmt.name}.{member.name}",
                            "kind": "method",
                            "line": member.lineno,
                            "doc": ast.get_docstring(member) or "",
                            "node": member,
                        }
                    )
    return targets


def audit_docstring_coverage(
    source: str,
    filename: str = "<input>",
    include_private: bool = False,
) -> dict[str, Any]:
    """Calculate docstring coverage across module, class, function, and method definitions."""
    tree = _parse_source(source, filename=filename)
    targets = _collect_targets(tree, include_private=include_private)
    documented: list[str] = []
    missing: list[dict[str, Any]] = []

    for item in targets:
        if item["doc"].strip():
            documented.append(item["symbol"])
        else:
            missing.append({"symbol": item["symbol"], "kind": item["kind"], "line": item["line"]})

    total = len(targets)
    cov_pct = round((len(documented) / total) * 100.0, 1) if total else 100.0
    return {
        "filename": filename,
        "total_symbols": total,
        "documented_count": len(documented),
        "missing_count": len(missing),
        "coverage_pct": cov_pct,
        "documented": documented,
        "missing": missing,
    }


def check_docstring_parity(
    source: str,
    filename: str = "<input>",
    include_private: bool = False,
) -> dict[str, Any]:
    """Check Google-style Args and Returns sections against actual Python signatures."""
    tree = _parse_source(source, filename=filename)
    targets = _collect_targets(tree, include_private=include_private)
    issues: list[dict[str, Any]] = []
    checked_callables = 0

    for item in targets:
        node = item["node"]
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        doc = item["doc"].strip()
        if not doc:
            continue
        checked_callables += 1
        actual_params = _func_params(node)
        doc_args, has_returns_doc = _parse_google_sections(doc)

        if doc_args:
            missing_args = [p for p in actual_params if p not in doc_args]
            extra_args = [a for a in doc_args if a not in actual_params]
            if missing_args:
                issues.append(
                    {
                        "symbol": item["symbol"],
                        "line": item["line"],
                        "rule": "undocumented_arg",
                        "detail": f"Args section omits parameter(s): {', '.join(missing_args)}.",
                    }
                )
            if extra_args:
                issues.append(
                    {
                        "symbol": item["symbol"],
                        "line": item["line"],
                        "rule": "stale_documented_arg",
                        "detail": f"Args section references unknown parameter(s): {', '.join(extra_args)}.",
                    }
                )
        if _returns_value(node) and doc_args and not has_returns_doc:
            issues.append(
                {
                    "symbol": item["symbol"],
                    "line": item["line"],
                    "rule": "missing_returns_section",
                    "detail": "Callable returns a value but lacks a Returns: section.",
                }
            )

    return {
        "filename": filename,
        "checked_callables": checked_callables,
        "issue_count": len(issues),
        "all_in_sync": len(issues) == 0,
        "issues": issues,
    }


def suggest_docstring_stubs(
    source: str,
    filename: str = "<input>",
    include_private: bool = False,
) -> dict[str, Any]:
    """Generate starter Google-style docstring stubs for undocumented symbols."""
    tree = _parse_source(source, filename=filename)
    targets = _collect_targets(tree, include_private=include_private)
    stubs: list[dict[str, Any]] = []

    for item in targets:
        if item["doc"].strip():
            continue
        node = item["node"]
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            params = _func_params(node)
            lines = [f'"""Describe {item["symbol"]}.']
            if params:
                lines.extend(["", "Args:"])
                for p in params:
                    lines.append(f"    {p}: Description of {p}.")
            if _returns_value(node):
                lines.extend(["", "Returns:", "    Description of return value."])
            lines.append('"""')
            stub_text = "\n".join(lines)
        else:
            stub_text = f'"""Describe {item["symbol"]}."""'
        stubs.append({"symbol": item["symbol"], "kind": item["kind"], "line": item["line"], "stub": stub_text})

    return {
        "filename": filename,
        "stub_count": len(stubs),
        "stubs": stubs,
    }


def render_docstring_report(
    source: str,
    filename: str = "<input>",
    min_coverage_pct: float = 80.0,
    include_private: bool = False,
) -> dict[str, Any]:
    """Render a Markdown docstring coverage and parity report with threshold verdict."""
    cov = audit_docstring_coverage(source, filename=filename, include_private=include_private)
    parity = check_docstring_parity(source, filename=filename, include_private=include_private)
    passed = cov["coverage_pct"] >= min_coverage_pct and parity["all_in_sync"]

    lines = [
        f"## Docstring Audit Report: `{filename}`",
        "",
        f"- **Status**: `{'PASS' if passed else 'FAIL'}` (threshold >= {min_coverage_pct}%)",
        f"- **Coverage**: `{cov['coverage_pct']}%` ({cov['documented_count']}/{cov['total_symbols']})",
        f"- **Parity Issues**: {parity['issue_count']}",
    ]
    if cov["missing"]:
        lines.extend(["", "### Missing Docstrings"])
        for m in cov["missing"]:
            lines.append(f"- `{m['symbol']}` ({m['kind']}, L{m['line']})")
    if parity["issues"]:
        lines.extend(["", "### Signature Parity Issues"])
        for iss in parity["issues"]:
            lines.append(f"- `{iss['symbol']}` (`{iss['rule']}`, L{iss['line']}): {iss['detail']}")

    return {
        "passed": passed,
        "coverage": cov,
        "parity": parity,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_docstring_coverage",
        "description": "Measure docstring coverage across Python module, class, function, and method definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
                "include_private": {"type": "boolean", "default": False},
            },
            "required": ["source"],
        },
    },
    {
        "name": "check_docstring_parity",
        "description": "Check Google-style Args/Returns sections against actual Python function signatures.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
                "include_private": {"type": "boolean", "default": False},
            },
            "required": ["source"],
        },
    },
    {
        "name": "suggest_docstring_stubs",
        "description": "Generate starter Google-style docstring skeletons for undocumented symbols.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
                "include_private": {"type": "boolean", "default": False},
            },
            "required": ["source"],
        },
    },
    {
        "name": "render_docstring_report",
        "description": "Render a Markdown docstring coverage and signature-parity audit report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
                "min_coverage_pct": {"type": "number", "default": 80.0},
                "include_private": {"type": "boolean", "default": False},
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
    include_private = bool(args.get("include_private", False))
    if name == "audit_docstring_coverage":
        return audit_docstring_coverage(source=args["source"], filename=filename, include_private=include_private)
    if name == "check_docstring_parity":
        return check_docstring_parity(source=args["source"], filename=filename, include_private=include_private)
    if name == "suggest_docstring_stubs":
        return suggest_docstring_stubs(source=args["source"], filename=filename, include_private=include_private)
    if name == "render_docstring_report":
        return render_docstring_report(
            source=args["source"],
            filename=filename,
            min_coverage_pct=float(args.get("min_coverage_pct", 80.0)),
            include_private=include_private,
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Python Public API Docstring Coverage Auditor MCP plugin")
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
