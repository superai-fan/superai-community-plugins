"""Pure-stdlib AST pytest test-suite quality auditor and API gap scanner."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-pytest-gap-scan"

_MOCK_MARKERS = {"patch", "MagicMock", "Mock", "AsyncMock", "monkeypatch"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_test_file",
        "description": "Audit a single pytest file for missing/trivial assertions, skips, excessive mocks, and long tests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "max_test_lines": {"type": "integer"},
                "max_mocks_per_test": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "find_api_gaps",
        "description": "Compare public source APIs against pytest test files to find untested functions and methods.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sources": {"type": "object", "description": "Mapping of source filename to Python source."},
                "tests": {"type": "object", "description": "Mapping of test filename to pytest source."},
            },
            "required": ["sources", "tests"],
        },
    },
    {
        "name": "recommend_test_cases",
        "description": "Prioritize untested public APIs by complexity and emit suggested pytest case skeletons.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sources": {"type": "object"},
                "tests": {"type": "object"},
                "top_n": {"type": "integer"},
            },
            "required": ["sources", "tests"],
        },
    },
    {
        "name": "score_suite_health",
        "description": "Compute an overall 0-100 quality score across source and test file maps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sources": {"type": "object"},
                "tests": {"type": "object"},
            },
            "required": ["sources", "tests"],
        },
    },
    {
        "name": "list_test_inventory",
        "description": "Inventory pytest functions, fixtures used, markers, and assertion counts in a test file.",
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


def _count_asserts(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[int, int]:
    real_asserts = 0
    trivial_asserts = 0
    for node in ast.walk(fn):
        if isinstance(node, ast.Assert):
            if isinstance(node.test, ast.Constant) and bool(node.test.value):
                trivial_asserts += 1
            else:
                real_asserts += 1
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr in ("raises", "warns", "fail"):
                real_asserts += 1
            elif isinstance(node.func, ast.Attribute) and node.func.attr.startswith("assert"):
                real_asserts += 1
    return real_asserts, trivial_asserts


def _count_mocks(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    hits = 0
    for node in ast.walk(fn):
        if isinstance(node, ast.Name) and node.id in _MOCK_MARKERS:
            hits += 1
        elif isinstance(node, ast.Attribute) and node.attr in _MOCK_MARKERS:
            hits += 1
    return hits


def _decorator_names(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    return [ast.unparse(d) for d in fn.decorator_list]


def _is_test_func(node: ast.AST) -> bool:
    return isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")


def _iter_tests(tree: ast.Module) -> list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, str]]:
    found: list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, str]] = []
    for stmt in tree.body:
        if _is_test_func(stmt):
            found.append((stmt, stmt.name))  # type: ignore[arg-type]
        elif isinstance(stmt, ast.ClassDef) and stmt.name.startswith("Test"):
            for item in stmt.body:
                if _is_test_func(item):
                    found.append((item, f"{stmt.name}::{item.name}"))  # type: ignore[arg-type]
    return found


def list_test_inventory(source: str, filename: str = "<string>") -> dict[str, Any]:
    """List pytest functions with assertion counts, markers, and fixtures."""
    tree = _parse(source, filename)
    items: list[dict[str, Any]] = []
    for fn, qual in _iter_tests(tree):
        asserts, trivial = _count_asserts(fn)
        decs = _decorator_names(fn)
        fixtures = [a.arg for a in fn.args.args if a.arg not in ("self", "cls")]
        items.append({
            "name": qual,
            "lineno": fn.lineno,
            "lines": max(1, (fn.end_lineno or fn.lineno) - fn.lineno + 1),
            "assertions": asserts,
            "trivial_assertions": trivial,
            "mocks": _count_mocks(fn),
            "decorators": decs,
            "fixtures": fixtures,
        })
    return {"filename": filename, "test_count": len(items), "tests": items}


def audit_test_file(
    source: str,
    filename: str = "<string>",
    max_test_lines: int = 60,
    max_mocks_per_test: int = 4,
) -> dict[str, Any]:
    """Audit a single pytest file for quality anti-patterns."""
    inv = list_test_inventory(source, filename=filename)
    findings: list[dict[str, Any]] = []
    skipped_count = 0

    for item in inv["tests"]:
        is_skipped = any("skip" in d.lower() or "xfail" in d.lower() for d in item["decorators"])
        if is_skipped:
            skipped_count += 1
            findings.append({
                "code": "TST003",
                "severity": "low",
                "test": item["name"],
                "line": item["lineno"],
                "message": "Test is marked skip/xfail",
            })
        if item["trivial_assertions"] > 0:
            findings.append({
                "code": "TST001",
                "severity": "high",
                "test": item["name"],
                "line": item["lineno"],
                "message": f"Test contains {item['trivial_assertions']} trivial constant assertion(s)",
            })
        if item["assertions"] == 0 and not is_skipped:
            findings.append({
                "code": "TST002",
                "severity": "high",
                "test": item["name"],
                "line": item["lineno"],
                "message": "Test contains no real assertions",
            })
        if item["mocks"] > max_mocks_per_test:
            findings.append({
                "code": "TST004",
                "severity": "medium",
                "test": item["name"],
                "line": item["lineno"],
                "message": f"Test references mocks {item['mocks']} times (limit {max_mocks_per_test})",
            })
        if item["lines"] > max_test_lines:
            findings.append({
                "code": "TST005",
                "severity": "low",
                "test": item["name"],
                "line": item["lineno"],
                "message": f"Test spans {item['lines']} lines (limit {max_test_lines})",
            })

    return {
        "filename": filename,
        "test_count": inv["test_count"],
        "skipped_count": skipped_count,
        "finding_count": len(findings),
        "findings": findings,
    }


def _branch_score(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    score = 1
    for node in ast.walk(fn):
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)):
            score += 1
    return score


def _collect_public_apis(sources: dict[str, str]) -> list[dict[str, Any]]:
    apis: list[dict[str, Any]] = []
    for fname, src in sorted(sources.items()):
        tree = _parse(src, fname)
        for stmt in tree.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and not stmt.name.startswith("_"):
                apis.append({
                    "filename": fname,
                    "name": stmt.name,
                    "qualname": stmt.name,
                    "lineno": stmt.lineno,
                    "params": len(stmt.args.args) + len(stmt.args.kwonlyargs),
                    "complexity": _branch_score(stmt),
                })
            elif isinstance(stmt, ast.ClassDef) and not stmt.name.startswith("_"):
                for item in stmt.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not item.name.startswith("_"):
                        apis.append({
                            "filename": fname,
                            "name": item.name,
                            "qualname": f"{stmt.name}.{item.name}",
                            "lineno": item.lineno,
                            "params": max(0, len(item.args.args) - 1) + len(item.args.kwonlyargs),
                            "complexity": _branch_score(item),
                        })
    return apis


def _collect_test_refs(tests: dict[str, str]) -> tuple[set[str], list[str]]:
    refs: set[str] = set()
    test_names: list[str] = []
    for fname, src in sorted(tests.items()):
        tree = _parse(src, fname)
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                refs.add(node.id)
            elif isinstance(node, ast.Attribute):
                refs.add(node.attr)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value.isidentifier():
                    refs.add(node.value)
        for _, qname in _iter_tests(tree):
            test_names.append(qname.lower())
    return refs, test_names


def find_api_gaps(sources: dict[str, str], tests: dict[str, str]) -> dict[str, Any]:
    """Identify public source functions and methods lacking references in pytest files."""
    if not isinstance(sources, dict) or not sources:
        raise ValueError("sources must be a non-empty mapping")
    if not isinstance(tests, dict):
        raise ValueError("tests must be a mapping")
    apis = _collect_public_apis(sources)
    refs, test_names = _collect_test_refs(tests)

    covered: list[str] = []
    untested: list[dict[str, Any]] = []
    for api in apis:
        nm = api["name"]
        matched = nm in refs or any(nm.lower() in tn for tn in test_names)
        if matched:
            covered.append(api["qualname"])
        else:
            untested.append(api)

    pct = round((len(covered) / len(apis)) * 100.0, 2) if apis else 100.0
    return {
        "total_public_apis": len(apis),
        "covered_count": len(covered),
        "untested_count": len(untested),
        "api_coverage_pct": pct,
        "covered_apis": covered,
        "untested_apis": untested,
    }


def recommend_test_cases(sources: dict[str, str], tests: dict[str, str], top_n: int = 10) -> dict[str, Any]:
    """Rank untested public APIs by complexity and emit suggested test stubs."""
    gaps = find_api_gaps(sources, tests)
    ranked = sorted(
        gaps["untested_apis"],
        key=lambda a: (a["complexity"] * 2 + a["params"], a["qualname"]),
        reverse=True,
    )
    recs: list[dict[str, Any]] = []
    for api in ranked[: max(1, int(top_n))]:
        priority = "high" if api["complexity"] >= 4 else ("medium" if api["complexity"] >= 2 else "low")
        recs.append({
            "qualname": api["qualname"],
            "filename": api["filename"],
            "complexity": api["complexity"],
            "priority": priority,
            "suggested_test_name": f"test_{api['qualname'].lower().replace('.', '_')}",
        })
    return {"total_untested": gaps["untested_count"], "recommendations": recs}


def score_suite_health(sources: dict[str, str], tests: dict[str, str]) -> dict[str, Any]:
    """Compute a 0-100 composite test-suite health score."""
    gaps = find_api_gaps(sources, tests)
    total_tests = 0
    total_findings = 0
    high_findings = 0
    for fname, src in sorted(tests.items()):
        aud = audit_test_file(src, filename=fname)
        total_tests += aud["test_count"]
        total_findings += aud["finding_count"]
        high_findings += sum(1 for f in aud["findings"] if f["severity"] == "high")

    cov_component = gaps["api_coverage_pct"] * 0.6
    hygiene_penalty = min(40.0, high_findings * 12.0 + (total_findings - high_findings) * 3.0)
    score = round(max(0.0, min(100.0, cov_component + (40.0 - hygiene_penalty))), 2)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "total_tests": total_tests,
        "api_coverage_pct": gaps["api_coverage_pct"],
        "untested_count": gaps["untested_count"],
        "total_findings": total_findings,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_test_file":
            result = audit_test_file(
                payload["source"],
                filename=str(payload.get("filename", "<string>")),
                max_test_lines=int(payload.get("max_test_lines", 60)),
                max_mocks_per_test=int(payload.get("max_mocks_per_test", 4)),
            )
        elif name == "find_api_gaps":
            result = find_api_gaps(payload["sources"], payload["tests"])
        elif name == "recommend_test_cases":
            result = recommend_test_cases(payload["sources"], payload["tests"], top_n=int(payload.get("top_n", 10)))
        elif name == "score_suite_health":
            result = score_suite_health(payload["sources"], payload["tests"])
        elif name == "list_test_inventory":
            result = list_test_inventory(payload["source"], filename=str(payload.get("filename", "<string>")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline pytest suite gap scanner")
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
