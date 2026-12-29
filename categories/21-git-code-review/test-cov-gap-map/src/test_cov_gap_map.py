"""Changed-Function to Unit-Test Gap Mapper (test-cov-gap-map).

Pure Python 3.12 stdlib static analyzer using ast.parse only:
- Extracts source functions, methods, and classes with branch complexity scores
- Scans test files for imported names, attribute calls, and direct references
- Highlights untested changed symbols and ranks test-writing priorities
- Renders Markdown gap report with coverage percentages
"""

from __future__ import annotations

import argparse
import ast
import json
from typing import Any

PLUGIN_ID = "superai-test-cov-gap-map"

_SENSITIVE_MARKERS = ("auth", "token", "pay", "bill", "crypto", "parse", "valid", "delete", "migrate", "sec")


def _parse_ast(source: str, filename: str) -> ast.Module:
    if not isinstance(source, str):
        raise ValueError(f"Source for '{filename}' must be a string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error in '{filename}' at line {exc.lineno}: {exc.msg}") from exc


def _branch_score(node: ast.AST) -> int:
    score = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(1, len(child.values) - 1)
    return score


def _extract_source_symbols(sources: dict[str, str], include_private: bool = False) -> list[dict[str, Any]]:
    if not isinstance(sources, dict) or not sources:
        raise ValueError("'sources' must be a non-empty mapping of path -> Python source.")

    symbols: list[dict[str, Any]] = []
    for path in sorted(sources):
        tree = _parse_ast(sources[path], path)
        for stmt in tree.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not include_private and stmt.name.startswith("_"):
                    continue
                symbols.append(
                    {
                        "id": f"{path}:{stmt.name}",
                        "path": path,
                        "name": stmt.name,
                        "lookup_name": stmt.name,
                        "kind": "function",
                        "public": not stmt.name.startswith("_"),
                        "branches": _branch_score(stmt),
                        "lineno": stmt.lineno,
                    }
                )
            elif isinstance(stmt, ast.ClassDef):
                if not include_private and stmt.name.startswith("_"):
                    continue
                symbols.append(
                    {
                        "id": f"{path}:{stmt.name}",
                        "path": path,
                        "name": stmt.name,
                        "lookup_name": stmt.name,
                        "kind": "class",
                        "public": not stmt.name.startswith("_"),
                        "branches": _branch_score(stmt),
                        "lineno": stmt.lineno,
                    }
                )
                for member in stmt.body:
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if member.name.startswith("_") and not include_private:
                            continue
                        symbols.append(
                            {
                                "id": f"{path}:{stmt.name}.{member.name}",
                                "path": path,
                                "name": f"{stmt.name}.{member.name}",
                                "lookup_name": member.name,
                                "kind": "method",
                                "public": not member.name.startswith("_"),
                                "branches": _branch_score(member),
                                "lineno": member.lineno,
                            }
                        )
    return symbols


def _extract_test_references(tests: dict[str, str]) -> dict[str, list[str]]:
    if not isinstance(tests, dict):
        raise ValueError("'tests' must be a mapping of path -> Python test source.")

    refs: dict[str, list[str]] = {}

    def add_ref(token: str, tpath: str) -> None:
        bucket = refs.setdefault(token, [])
        if tpath not in bucket:
            bucket.append(tpath)

    for tpath in sorted(tests):
        tree = _parse_ast(tests[tpath], tpath)
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                add_ref(node.id, tpath)
            elif isinstance(node, ast.Attribute):
                add_ref(node.attr, tpath)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    add_ref(alias.name, tpath)
    return refs


def _risk_score(sym: dict[str, Any]) -> tuple[float, list[str]]:
    score = float(sym["branches"]) * 1.5
    reasons: list[str] = []
    if sym["branches"] >= 4:
        reasons.append(f"high branch count ({sym['branches']})")
    if sym["public"]:
        score += 2.0
        reasons.append("public API surface")
    lower = sym["name"].lower()
    hits = [m for m in _SENSITIVE_MARKERS if m in lower]
    if hits:
        score += 3.0
        reasons.append(f"sensitive domain ({', '.join(hits[:2])})")
    if sym["kind"] == "class":
        score += 0.5
    return round(score, 2), reasons


def map_symbols_to_tests(
    sources: dict[str, str],
    tests: dict[str, str],
    include_private: bool = False,
) -> dict[str, Any]:
    """Cross-map Python source symbols against referencing test files."""
    symbols = _extract_source_symbols(sources, include_private=include_private)
    refs = _extract_test_references(tests)

    mapped: list[dict[str, Any]] = []
    covered_count = 0
    for sym in symbols:
        matched_tests = sorted(set(refs.get(sym["lookup_name"], [])) | set(refs.get(sym["name"], [])))
        is_covered = len(matched_tests) > 0
        if is_covered:
            covered_count += 1
        mapped.append(
            {
                **sym,
                "covered": is_covered,
                "referencing_tests": matched_tests,
            }
        )

    total = len(mapped)
    pct = round((covered_count / total) * 100.0, 1) if total else 100.0
    return {
        "total_symbols": total,
        "covered_symbols": covered_count,
        "uncovered_symbols": total - covered_count,
        "coverage_pct": pct,
        "symbols": mapped,
    }


def find_changed_test_gaps(
    sources: dict[str, str],
    tests: dict[str, str],
    changed_symbols: list[str],
    include_private: bool = False,
) -> dict[str, Any]:
    """Check whether specific changed symbols have matching unit-test references."""
    if not isinstance(changed_symbols, list):
        raise ValueError("'changed_symbols' must be a list of symbol names or ids.")

    mapping = map_symbols_to_tests(sources, tests, include_private=include_private)
    targets = {str(s).strip() for s in changed_symbols if str(s).strip()}

    matched: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    for sym in mapping["symbols"]:
        if sym["id"] in targets or sym["name"] in targets or sym["lookup_name"] in targets:
            matched.append(sym)
            if not sym["covered"]:
                risk, reasons = _risk_score(sym)
                gaps.append({**sym, "risk_score": risk, "reasons": reasons})

    gaps.sort(key=lambda item: (-item["risk_score"], item["id"]))
    pct = round(((len(matched) - len(gaps)) / len(matched)) * 100.0, 1) if matched else 100.0
    return {
        "changed_checked": len(matched),
        "changed_gap_count": len(gaps),
        "changed_coverage_pct": pct,
        "gaps": gaps,
        "matched_symbols": matched,
    }


def rank_test_priorities(
    sources: dict[str, str],
    tests: dict[str, str],
    include_private: bool = False,
    top_n: int = 10,
) -> dict[str, Any]:
    """Rank untested symbols by branch complexity, public visibility, and sensitivity."""
    if top_n < 1:
        raise ValueError("'top_n' must be >= 1.")
    mapping = map_symbols_to_tests(sources, tests, include_private=include_private)
    priorities: list[dict[str, Any]] = []
    for sym in mapping["symbols"]:
        if sym["covered"]:
            continue
        score, reasons = _risk_score(sym)
        level = "high" if score >= 7.0 else ("medium" if score >= 4.0 else "low")
        priorities.append(
            {
                "id": sym["id"],
                "name": sym["name"],
                "kind": sym["kind"],
                "branches": sym["branches"],
                "risk_score": score,
                "priority": level,
                "reasons": reasons,
                "suggested_test_name": f"test_{sym['lookup_name'].lower()}",
            }
        )
    priorities.sort(key=lambda item: (-item["risk_score"], item["id"]))
    return {
        "overall_coverage_pct": mapping["coverage_pct"],
        "total_gaps": len(priorities),
        "priorities": priorities[:top_n],
    }


def render_gap_report(
    sources: dict[str, str],
    tests: dict[str, str],
    changed_symbols: list[str] | None = None,
    include_private: bool = False,
) -> dict[str, Any]:
    """Render a Markdown report summarizing test reference coverage and top gaps."""
    ranking = rank_test_priorities(sources, tests, include_private=include_private, top_n=10)
    lines = [
        "## Test Coverage Gap Report",
        "",
        f"- **Symbol Reference Coverage**: `{ranking['overall_coverage_pct']}%`",
        f"- **Total Untested Symbols**: {ranking['total_gaps']}",
        "",
    ]

    if changed_symbols:
        chg = find_changed_test_gaps(sources, tests, changed_symbols, include_private=include_private)
        lines.append(
            f"- **Changed Symbol Coverage**: `{chg['changed_coverage_pct']}%` ({chg['changed_gap_count']} gap(s) in {chg['changed_checked']} changed symbol(s))"
        )
        lines.append("")

    if ranking["priorities"]:
        lines.append("### Priority Test Backlog")
        for item in ranking["priorities"]:
            reason_str = "; ".join(item["reasons"]) if item["reasons"] else "untested symbol"
            lines.append(
                f"- [{item['priority'].upper()}] `{item['id']}` (score={item['risk_score']}): {reason_str} -> suggest `{item['suggested_test_name']}`"
            )
    else:
        lines.append("All extracted symbols have matching unit-test references.")

    return {
        "ranking": ranking,
        "markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "map_symbols_to_tests",
        "description": "Cross-map Python source functions/classes against referencing unit-test files via AST.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sources": {"type": "object"},
                "tests": {"type": "object"},
                "include_private": {"type": "boolean", "default": False},
            },
            "required": ["sources", "tests"],
        },
    },
    {
        "name": "find_changed_test_gaps",
        "description": "Identify untested coverage gaps among specified changed symbols.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sources": {"type": "object"},
                "tests": {"type": "object"},
                "changed_symbols": {"type": "array", "items": {"type": "string"}},
                "include_private": {"type": "boolean", "default": False},
            },
            "required": ["sources", "tests", "changed_symbols"],
        },
    },
    {
        "name": "rank_test_priorities",
        "description": "Rank untested Python symbols by branch complexity, public visibility, and sensitivity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sources": {"type": "object"},
                "tests": {"type": "object"},
                "include_private": {"type": "boolean", "default": False},
                "top_n": {"type": "integer", "default": 10},
            },
            "required": ["sources", "tests"],
        },
    },
    {
        "name": "render_gap_report",
        "description": "Render a Markdown test-gap report with coverage percentage and prioritized backlog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sources": {"type": "object"},
                "tests": {"type": "object"},
                "changed_symbols": {"type": "array", "items": {"type": "string"}},
                "include_private": {"type": "boolean", "default": False},
            },
            "required": ["sources", "tests"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "map_symbols_to_tests":
        return map_symbols_to_tests(
            sources=args["sources"],
            tests=args["tests"],
            include_private=bool(args.get("include_private", False)),
        )
    if name == "find_changed_test_gaps":
        return find_changed_test_gaps(
            sources=args["sources"],
            tests=args["tests"],
            changed_symbols=args["changed_symbols"],
            include_private=bool(args.get("include_private", False)),
        )
    if name == "rank_test_priorities":
        return rank_test_priorities(
            sources=args["sources"],
            tests=args["tests"],
            include_private=bool(args.get("include_private", False)),
            top_n=int(args.get("top_n", 10)),
        )
    if name == "render_gap_report":
        return render_gap_report(
            sources=args["sources"],
            tests=args["tests"],
            changed_symbols=args.get("changed_symbols"),
            include_private=bool(args.get("include_private", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Changed-Function to Unit-Test Gap Mapper MCP plugin")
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
