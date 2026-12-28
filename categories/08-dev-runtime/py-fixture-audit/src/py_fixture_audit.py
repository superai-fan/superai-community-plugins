"""Pure-stdlib multi-file AST pytest fixture graph and hygiene auditor."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-py-fixture-audit"

_SCOPE_RANK = {"function": 1, "class": 2, "module": 3, "package": 4, "session": 5}
_BUILTIN_FIXTURES = {"tmp_path", "tmp_path_factory", "tmpdir", "monkeypatch", "capsys", "capfd", "caplog", "request", "pytestconfig", "recwarn"}
_RESOURCE_HINTS = ("conn", "client", "server", "db", "pool", "socket", "handle", "lock", "file", "engine")

_RULE_CATALOG: dict[str, dict[str, str]] = {
    "FX001": {"severity": "low", "title": "Unused pytest fixture", "hint": "Remove unused fixture or mark autouse=True if side effects are intentional."},
    "FX002": {"severity": "medium", "title": "Duplicate fixture name across files", "hint": "Rename or consolidate shared fixtures into conftest.py to avoid silent overrides."},
    "FX003": {"severity": "high", "title": "Fixture scope mismatch", "hint": "A broader-scoped fixture cannot depend on a narrower-scoped fixture."},
    "FX004": {"severity": "medium", "title": "Broad-scope fixture returns mutable container", "hint": "Return an immutable value or use function scope to prevent cross-test state leakage."},
    "FX005": {"severity": "medium", "title": "Resource fixture lacks yield teardown", "hint": "Prefer yielding resources and closing them in teardown/finally after yield."},
    "FX006": {"severity": "low", "title": "Excessive autouse fixture usage", "hint": "Reserve autouse=True for truly universal setup; prefer explicit fixture parameters."},
}

_PENALTY = {"high": 18, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_fixtures",
        "description": "Run all pytest fixture checks (FX001-FX006) across a multi-file source map.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object", "description": "Mapping of filename to Python test/conftest source."},
            },
            "required": ["files"],
        },
    },
    {
        "name": "build_fixture_graph",
        "description": "Build fixture definitions, dependency edges, and consumer test mappings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "find_unused_fixtures",
        "description": "List non-autouse fixtures never requested by tests or other fixtures.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "check_scope_mismatches",
        "description": "Detect broad-scope fixtures depending on narrower-scope fixtures.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "explain_rule",
        "description": "Explain a rule code (FX001-FX006) or list all built-in rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
            },
        },
    },
]


def _parse(source: str, filename: str) -> ast.Module:
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError in {filename} at line {exc.lineno}: {exc.msg}") from exc


def _fixture_meta(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, Any] | None:
    for dec in fn.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        is_fix = (isinstance(target, ast.Attribute) and target.attr == "fixture") or (isinstance(target, ast.Name) and target.id == "fixture")
        if not is_fix:
            continue
        scope = "function"
        autouse = False
        name = fn.name
        if isinstance(dec, ast.Call):
            if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                scope = dec.args[0].value.lower()
            for kw in dec.keywords:
                if kw.arg == "scope" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    scope = kw.value.value.lower()
                elif kw.arg == "autouse" and isinstance(kw.value, ast.Constant):
                    autouse = bool(kw.value.value)
                elif kw.arg == "name" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    name = kw.value.value
        has_yield = any(isinstance(sub, (ast.Yield, ast.YieldFrom)) for sub in ast.walk(fn))
        returns_mutable = any(
            isinstance(sub, ast.Return) and isinstance(sub.value, (ast.List, ast.Dict, ast.Set))
            for sub in ast.walk(fn)
        )
        deps = [a.arg for a in fn.args.args if a.arg not in ("self", "cls")]
        return {
            "name": name,
            "func_name": fn.name,
            "lineno": fn.lineno,
            "scope": scope,
            "autouse": autouse,
            "has_yield": has_yield,
            "returns_mutable": returns_mutable,
            "deps": deps,
        }
    return None


def _extract_suite(files: dict[str, str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object")
    fixtures: list[dict[str, Any]] = []
    tests: list[dict[str, Any]] = []
    for fname, src in sorted(files.items()):
        if not isinstance(fname, str) or not isinstance(src, str):
            raise ValueError("Each entry in files must map string filename to string source")
        tree = _parse(src, fname)
        for stmt in tree.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                meta = _fixture_meta(stmt)
                if meta:
                    fixtures.append({"filename": fname, **meta})
                elif stmt.name.startswith("test_"):
                    params = [a.arg for a in stmt.args.args]
                    tests.append({"filename": fname, "name": stmt.name, "params": params})
            elif isinstance(stmt, ast.ClassDef) and stmt.name.startswith("Test"):
                for item in stmt.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test_"):
                        params = [a.arg for a in item.args.args if a.arg not in ("self", "cls")]
                        tests.append({"filename": fname, "name": f"{stmt.name}::{item.name}", "params": params})
    return fixtures, tests


def _make_finding(code: str, filename: str, fixture: str, lineno: int, message: str) -> dict[str, Any]:
    meta = _RULE_CATALOG[code]
    return {
        "code": code,
        "severity": meta["severity"],
        "filename": filename,
        "fixture": fixture,
        "line": lineno,
        "title": meta["title"],
        "message": message,
        "hint": meta["hint"],
    }


def build_fixture_graph(files: dict[str, str]) -> dict[str, Any]:
    """Build fixture definitions, dependency edges, and consumer test mappings."""
    fixtures, tests = _extract_suite(files)
    consumers: dict[str, list[str]] = defaultdict(list)
    for t in tests:
        for p in t["params"]:
            consumers[p].append(f"{t['filename']}::{t['name']}")
    for f in fixtures:
        for dep in f["deps"]:
            consumers[dep].append(f"fixture:{f['name']}")
    return {
        "fixture_count": len(fixtures),
        "test_count": len(tests),
        "fixtures": [{**f, "consumers": sorted(set(consumers.get(f["name"], [])))} for f in fixtures],
        "tests": tests,
    }


def audit_fixtures(files: dict[str, str]) -> dict[str, Any]:
    """Audit pytest fixtures across files against rules FX001-FX006."""
    fixtures, tests = _extract_suite(files)
    findings: list[dict[str, Any]] = []
    by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    referenced: set[str] = set()
    for t in tests:
        referenced.update(t["params"])
    for f in fixtures:
        by_name[f["name"]].append(f)
        referenced.update(f["deps"])

    for name, defs in sorted(by_name.items()):
        if len(defs) > 1:
            for d in defs[1:]:
                findings.append(_make_finding("FX002", d["filename"], name, d["lineno"], f"Fixture '{name}' redefined (also in {defs[0]['filename']})"))

    latest_by_name = {f["name"]: f for f in fixtures}
    for f in fixtures:
        fname = f["filename"]
        name = f["name"]
        if not f["autouse"] and name not in referenced:
            findings.append(_make_finding("FX001", fname, name, f["lineno"], f"Fixture '{name}' is never requested by any test or fixture"))
        if f["autouse"]:
            findings.append(_make_finding("FX006", fname, name, f["lineno"], f"Fixture '{name}' uses autouse=True; verify implicit setup is warranted"))
        scope_r = _SCOPE_RANK.get(f["scope"], 1)
        if scope_r >= 3 and f["returns_mutable"]:
            findings.append(_make_finding("FX004", fname, name, f["lineno"], f"'{f['scope']}'-scoped fixture '{name}' returns mutable container"))
        if not f["has_yield"] and any(h in name.lower() for h in _RESOURCE_HINTS):
            findings.append(_make_finding("FX005", fname, name, f["lineno"], f"Resource-like fixture '{name}' uses return instead of yield teardown"))
        for dep in f["deps"]:
            if dep in _BUILTIN_FIXTURES or dep not in latest_by_name:
                continue
            dep_scope = latest_by_name[dep]["scope"]
            dep_r = _SCOPE_RANK.get(dep_scope, 1)
            if scope_r > dep_r:
                findings.append(_make_finding(
                    "FX003", fname, name, f["lineno"],
                    f"'{f['scope']}' fixture '{name}' depends on narrower '{dep_scope}' fixture '{dep}'",
                ))

    penalty = sum(_PENALTY.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "fixture_count": len(fixtures),
        "test_count": len(tests),
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "counts_by_code": dict(Counter(f["code"] for f in findings)),
        "findings": findings,
    }


def find_unused_fixtures(files: dict[str, str]) -> dict[str, Any]:
    """List only FX001 unused non-autouse fixtures."""
    rep = audit_fixtures(files)
    hits = [f for f in rep["findings"] if f["code"] == "FX001"]
    return {"count": len(hits), "unused": hits}


def check_scope_mismatches(files: dict[str, str]) -> dict[str, Any]:
    """Return only FX003 fixture scope mismatch findings."""
    rep = audit_fixtures(files)
    hits = [f for f in rep["findings"] if f["code"] == "FX003"]
    return {"count": len(hits), "mismatches": hits}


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
        if name == "audit_fixtures":
            result = audit_fixtures(payload["files"])
        elif name == "build_fixture_graph":
            result = build_fixture_graph(payload["files"])
        elif name == "find_unused_fixtures":
            result = find_unused_fixtures(payload["files"])
        elif name == "check_scope_mismatches":
            result = check_scope_mismatches(payload["files"])
        elif name == "explain_rule":
            result = explain_rule(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline pytest fixture graph auditor")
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
