"""Pure-Python AST test mock hygiene auditor (superai-py-mock-spec-audit)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-mock-spec-audit"

_MOCK_CTORS = frozenset({"Mock", "MagicMock", "AsyncMock", "NonCallableMock", "NonCallableMagicMock"})
_PATCH_ATTRS = frozenset({"object", "multiple", "dict"})
_ASSERT_PREFIXES = ("assert_", "assert")
_STDLIB_PREFIXES = (
    "os", "sys", "time", "datetime", "json", "re", "pathlib",
    "math", "random", "collections", "itertools", "functools",
    "io", "logging", "threading", "asyncio", "tempfile",
)
_SEVERITY_WEIGHTS = {"high": 18, "medium": 10, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_mock_hygiene",
        "description": "Audit a single Python test module for MS001-MS007 mock hygiene issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Python test source code."},
                "max_mocks_per_test": {"type": "integer", "default": 4},
                "max_patch_depth": {"type": "integer", "default": 4},
            },
            "required": ["source"],
        },
    },
    {
        "name": "audit_mock_batch",
        "description": "Audit multiple test files and rank suites by mock risk score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "source": {"type": "string"},
                        },
                        "required": ["path", "source"],
                    },
                },
                "max_mocks_per_test": {"type": "integer", "default": 4},
                "max_patch_depth": {"type": "integer", "default": 4},
            },
            "required": ["files"],
        },
    },
    {
        "name": "extract_patch_inventory",
        "description": "Extract inventory of Mock/MagicMock, patch, and monkeypatch calls.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "score_mock_density",
        "description": "Compute per-test mock count, assertion coverage ratio, and density tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "max_mocks_per_test": {"type": "integer", "default": 4},
            },
            "required": ["source"],
        },
    },
    {
        "name": "suggest_mock_fixes",
        "description": "Generate concrete spec_set/autospec and refactor snippets for findings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "max_mocks_per_test": {"type": "integer", "default": 4},
                "max_patch_depth": {"type": "integer", "default": 4},
            },
            "required": ["source"],
        },
    },
]


def _dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _dotted_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""


def _kw_map(call: ast.Call) -> dict[str, ast.AST]:
    return {kw.arg: kw.value for kw in call.keywords if kw.arg is not None}


def _is_truthy_node(node: ast.AST | None) -> bool:
    if node is None:
        return False
    if isinstance(node, ast.Constant):
        return bool(node.value)
    return True


def _classify_call(call: ast.Call) -> str | None:
    name = _dotted_name(call.func)
    if not name:
        return None
    tail = name.rsplit(".", 1)[-1]
    if tail in _MOCK_CTORS:
        return "mock_ctor"
    if tail == "patch" or (name.endswith((".patch.object", ".patch.multiple", ".patch.dict"))):
        return "patch"
    if name in {"patch.object", "patch.multiple", "patch.dict"}:
        return "patch"
    if name.endswith(".setattr") and "monkeypatch" in name:
        return "monkeypatch"
    return None


def _patch_variant(call: ast.Call) -> str:
    name = _dotted_name(call.func)
    parts = name.split(".")
    if len(parts) >= 2 and parts[-2] == "patch" and parts[-1] in _PATCH_ATTRS:
        return parts[-1]
    return "target"


def _patch_target_str(call: ast.Call) -> str:
    if not call.args:
        return ""
    first = call.args[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        return first.value
    if len(call.args) >= 2 and isinstance(call.args[1], ast.Constant) and isinstance(call.args[1].value, str):
        owner = _dotted_name(first) or "<expr>"
        return f"{owner}.{call.args[1].value}"
    return ""


def _make_finding(
    rule: str,
    severity: str,
    lineno: int,
    message: str,
    symbol: str = "",
    hint: str = "",
) -> dict[str, Any]:
    return {
        "rule": rule,
        "severity": severity,
        "line": lineno,
        "symbol": symbol,
        "message": message,
        "hint": hint,
    }


def _collect_test_functions(tree: ast.AST) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    found: list[ast.FunctionDef | ast.AsyncFunctionDef] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            found.append(node)
    found.sort(key=lambda fn: fn.lineno)
    return found


def _collect_mock_bindings(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, int]:
    bindings: dict[str, int] = {}
    patch_deco_count = 0
    for dec in fn.decorator_list:
        if isinstance(dec, ast.Call) and _classify_call(dec) == "patch":
            if _patch_variant(dec) != "dict":
                patch_deco_count += 1
    if patch_deco_count > 0:
        param_names = [arg.arg for arg in fn.args.args if arg.arg != "self"]
        for arg_name in param_names[:patch_deco_count]:
            bindings[arg_name] = fn.lineno
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign):
            if isinstance(node.value, ast.Call) and _classify_call(node.value) == "mock_ctor":
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        bindings[target.id] = node.lineno
        elif isinstance(node, ast.With):
            for item in node.items:
                if (
                    isinstance(item.context_expr, ast.Call)
                    and _classify_call(item.context_expr) in {"patch", "mock_ctor"}
                    and isinstance(item.optional_vars, ast.Name)
                ):
                    bindings[item.optional_vars.id] = item.context_expr.lineno
    return bindings


def _find_asserted_names(fn: ast.FunctionDef | ast.AsyncFunctionDef, mock_names: set[str]) -> set[str]:
    asserted: set[str] = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr.startswith(_ASSERT_PREFIXES):
                root = _dotted_name(node.func.value).split(".", 1)[0]
                if root in mock_names:
                    asserted.add(root)
        elif isinstance(node, ast.Assert):
            for sub in ast.walk(node.test):
                if isinstance(sub, ast.Name) and sub.id in mock_names:
                    asserted.add(sub.id)
    return asserted


def _check_fragile_target(target: str, lineno: int, max_depth: int) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    if not target:
        return issues
    parts = [p for p in target.split(".") if p]
    if len(parts) > max_depth:
        issues.append(_make_finding(
            "MS005", "medium", lineno,
            f"Patch target '{target}' is deeply nested ({len(parts)} segments > {max_depth}).",
            symbol=target,
            hint="Patch at the nearest consumer boundary or inject a dependency parameter.",
        ))
    if any(p.startswith("_") and not p.startswith("__") for p in parts):
        issues.append(_make_finding(
            "MS005", "medium", lineno,
            f"Patch target '{target}' relies on a private attribute.",
            symbol=target,
            hint="Prefer patching a public interface or passing a collaborator explicitly.",
        ))
    if parts and parts[0] in _STDLIB_PREFIXES and len(parts) >= 2:
        issues.append(_make_finding(
            "MS005", "low", lineno,
            f"Patch target '{target}' modifies a stdlib module attribute directly.",
            symbol=target,
            hint="Wrap stdlib usage in a thin adapter or patch the local module reference.",
        ))
    return issues


def _inspect_call_rules(
    call: ast.Call,
    max_patch_depth: int,
    findings: list[dict[str, Any]],
) -> None:
    kind = _classify_call(call)
    if kind is None:
        return
    kwargs = _kw_map(call)
    name = _dotted_name(call.func)
    if kind == "mock_ctor":
        has_spec = "spec" in kwargs or "spec_set" in kwargs
        if not has_spec:
            findings.append(_make_finding(
                "MS001", "high", call.lineno,
                f"{name}() lacks spec or spec_set and accepts arbitrary attributes.",
                symbol=name,
                hint=f"Use {name}(spec_set=TargetType) to catch signature drift.",
            ))
        rv = kwargs.get("return_value")
        if isinstance(rv, ast.Call) and _classify_call(rv) == "mock_ctor":
            findings.append(_make_finding(
                "MS006", "medium", call.lineno,
                f"{name}() nests a bare mock inside return_value=.",
                symbol=name,
                hint="Replace nested bare mocks with a typed fake or spec_set mock.",
            ))
        se = kwargs.get("side_effect")
        if isinstance(se, ast.Lambda) and isinstance(se.body, ast.Call) and _classify_call(se.body) == "mock_ctor":
            findings.append(_make_finding(
                "MS006", "medium", call.lineno,
                f"{name}() uses a lambda side_effect returning an unspec'd mock.",
                symbol=name,
                hint="Return a concrete value or typed stub object from side_effect.",
            ))
    elif kind == "patch":
        variant = _patch_variant(call)
        target = _patch_target_str(call)
        if variant in {"target", "object", "multiple"}:
            has_spec = _is_truthy_node(kwargs.get("autospec")) or "spec" in kwargs or "spec_set" in kwargs
            if not has_spec:
                findings.append(_make_finding(
                    "MS002", "high", call.lineno,
                    f"{name}({target!r}) lacks autospec=True or spec_set=.",
                    symbol=target or name,
                    hint="Pass autospec=True so call signatures and attribute names are verified.",
                ))
        if _is_truthy_node(kwargs.get("create")):
            findings.append(_make_finding(
                "MS007", "medium", call.lineno,
                f"{name}({target!r}) uses create=True, which can hide missing symbols.",
                symbol=target or name,
                hint="Remove create=True unless patching a dynamic attribute documented in code.",
            ))
        findings.extend(_check_fragile_target(target, call.lineno, max_patch_depth))


def audit_mock_hygiene(
    source: str,
    max_mocks_per_test: int = 4,
    max_patch_depth: int = 4,
) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    if max_mocks_per_test < 1 or max_patch_depth < 1:
        raise ValueError("thresholds must be >= 1")
    tree = ast.parse(source)
    findings: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            _inspect_call_rules(node, max_patch_depth, findings)
    tests = _collect_test_functions(tree)
    for fn in tests:
        bindings = _collect_mock_bindings(fn)
        asserted = _find_asserted_names(fn, set(bindings.keys()))
        for var_name, line in sorted(bindings.items(), key=lambda kv: kv[1]):
            if var_name not in asserted:
                findings.append(_make_finding(
                    "MS003", "low", line,
                    f"Mock '{var_name}' in {fn.name} is never asserted or referenced in an assert.",
                    symbol=f"{fn.name}:{var_name}",
                    hint=f"Assert behavior on '{var_name}' or verify observable return/state changes.",
                ))
        mock_calls = sum(
            1 for sub in ast.walk(fn)
            if isinstance(sub, ast.Call) and _classify_call(sub) in {"mock_ctor", "patch", "monkeypatch"}
        )
        if mock_calls > max_mocks_per_test:
            findings.append(_make_finding(
                "MS004", "medium", fn.lineno,
                f"Test '{fn.name}' uses {mock_calls} mock/patch calls (limit {max_mocks_per_test}).",
                symbol=fn.name,
                hint="Consolidate collaborators into a lightweight fake or split the test case.",
            ))
    findings.sort(key=lambda item: (item["line"], item["rule"], item["symbol"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(item["severity"], 5) for item in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    by_severity: dict[str, int] = {"high": 0, "medium": 0, "low": 0}
    for item in findings:
        by_rule[item["rule"]] = by_rule.get(item["rule"], 0) + 1
        by_severity[item["severity"]] = by_severity.get(item["severity"], 0) + 1
    return {
        "score": score,
        "test_count": len(tests),
        "finding_count": len(findings),
        "by_severity": by_severity,
        "by_rule": by_rule,
        "findings": findings,
    }


def audit_mock_batch(
    files: list[dict[str, Any]],
    max_mocks_per_test: int = 4,
    max_patch_depth: int = 4,
) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    results: list[dict[str, Any]] = []
    total_findings = 0
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        source = entry.get("source", "")
        report = audit_mock_hygiene(source, max_mocks_per_test, max_patch_depth)
        total_findings += report["finding_count"]
        results.append({
            "path": path,
            "score": report["score"],
            "finding_count": report["finding_count"],
            "by_severity": report["by_severity"],
            "by_rule": report["by_rule"],
        })
    results.sort(key=lambda item: (item["score"], -item["finding_count"], item["path"]))
    avg_score = round(sum(r["score"] for r in results) / len(results), 2)
    return {
        "file_count": len(results),
        "total_findings": total_findings,
        "average_score": avg_score,
        "ranked_files": results,
    }


def extract_patch_inventory(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    entries: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            kind = _classify_call(node)
            if kind is None:
                continue
            kwargs = _kw_map(node)
            entries.append({
                "line": node.lineno,
                "kind": kind,
                "callable": _dotted_name(node.func),
                "target": _patch_target_str(node),
                "has_spec": "spec" in kwargs or "spec_set" in kwargs,
                "has_autospec": _is_truthy_node(kwargs.get("autospec")),
                "has_create_true": _is_truthy_node(kwargs.get("create")),
                "keyword_args": sorted(kwargs.keys()),
            })
    entries.sort(key=lambda item: (item["line"], item["callable"]))
    counts: dict[str, int] = {}
    for item in entries:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    return {"total": len(entries), "by_kind": counts, "entries": entries}


def score_mock_density(source: str, max_mocks_per_test: int = 4) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    tests = _collect_test_functions(tree)
    rows: list[dict[str, Any]] = []
    for fn in tests:
        bindings = _collect_mock_bindings(fn)
        asserted = _find_asserted_names(fn, set(bindings.keys()))
        mock_calls = sum(
            1 for sub in ast.walk(fn)
            if isinstance(sub, ast.Call) and _classify_call(sub) in {"mock_ctor", "patch", "monkeypatch"}
        )
        ratio = round(len(asserted) / len(bindings), 2) if bindings else 1.0
        tier = "high" if mock_calls > max_mocks_per_test else ("moderate" if mock_calls >= 2 else "lean")
        rows.append({
            "test": fn.name,
            "line": fn.lineno,
            "mock_calls": mock_calls,
            "bound_mocks": len(bindings),
            "asserted_mocks": len(asserted),
            "assertion_ratio": ratio,
            "density_tier": tier,
        })
    return {
        "test_count": len(rows),
        "over_mocked_tests": sum(1 for r in rows if r["density_tier"] == "high"),
        "tests": rows,
    }


def suggest_mock_fixes(
    source: str,
    max_mocks_per_test: int = 4,
    max_patch_depth: int = 4,
) -> dict[str, Any]:
    report = audit_mock_hygiene(source, max_mocks_per_test, max_patch_depth)
    suggestions: list[dict[str, Any]] = []
    for finding in report["findings"]:
        rule = finding["rule"]
        sym = finding["symbol"]
        if rule == "MS001":
            snippet = f"{sym}(spec_set=ExpectedClass)"
        elif rule == "MS002":
            snippet = f"patch({sym!r}, autospec=True)"
        elif rule == "MS003":
            var_name = sym.split(":")[-1]
            snippet = f"{var_name}.assert_called_once()"
        elif rule == "MS004":
            snippet = "Replace repeated mocks with a small in-memory fake dataclass."
        elif rule == "MS005":
            snippet = f"Inject dependency instead of patching '{sym}'."
        elif rule == "MS006":
            snippet = "return_value=ExpectedResult(...) instead of nested Mock()"
        else:
            snippet = f"Remove create=True from patch({sym!r})."
        suggestions.append({
            "line": finding["line"],
            "rule": rule,
            "severity": finding["severity"],
            "suggested_change": snippet,
            "rationale": finding["hint"],
        })
    return {
        "score": report["score"],
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "audit_mock_hygiene":
            result = audit_mock_hygiene(
                source=params["source"],
                max_mocks_per_test=int(params.get("max_mocks_per_test", 4)),
                max_patch_depth=int(params.get("max_patch_depth", 4)),
            )
        elif name == "audit_mock_batch":
            result = audit_mock_batch(
                files=params["files"],
                max_mocks_per_test=int(params.get("max_mocks_per_test", 4)),
                max_patch_depth=int(params.get("max_patch_depth", 4)),
            )
        elif name == "extract_patch_inventory":
            result = extract_patch_inventory(source=params["source"])
        elif name == "score_mock_density":
            result = score_mock_density(
                source=params["source"],
                max_mocks_per_test=int(params.get("max_mocks_per_test", 4)),
            )
        elif name == "suggest_mock_fixes":
            result = suggest_mock_fixes(
                source=params["source"],
                max_mocks_per_test=int(params.get("max_mocks_per_test", 4)),
                max_patch_depth=int(params.get("max_patch_depth", 4)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Mock Spec Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as err:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {err}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
