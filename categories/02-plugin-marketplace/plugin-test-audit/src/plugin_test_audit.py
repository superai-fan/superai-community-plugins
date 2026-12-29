"""Multi-plugin pytest suite density and quality metrics rollup.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-test-audit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_test_suite_ast",
        "description": "Parse a pytest Python file via AST to count tests, asserts, skips, and CLI checks.",
        "inputSchema": {
            "type": "object",
            "required": ["source"],
            "properties": {
                "source": {"type": "string"},
                "source_loc": {"type": "integer"},
                "plugin_id": {"type": "string"},
            },
        },
    },
    {
        "name": "compute_quality_rollup",
        "description": "Aggregate test density, assertion ratios, and CLI coverage across plugins.",
        "inputSchema": {
            "type": "object",
            "required": ["suites"],
            "properties": {
                "suites": {"type": "array"},
            },
        },
    },
    {
        "name": "flag_regression_risks",
        "description": "Flag plugins with low test counts, tautology asserts, skips, or missing CLI tests.",
        "inputSchema": {
            "type": "object",
            "required": ["suites"],
            "properties": {
                "suites": {"type": "array"},
                "min_tests": {"type": "integer"},
                "min_asserts_per_test": {"type": "number"},
            },
        },
    },
    {
        "name": "compare_wave_quality",
        "description": "Compare baseline vs candidate wave pytest quality rollups.",
        "inputSchema": {
            "type": "object",
            "required": ["baseline", "candidate"],
            "properties": {
                "baseline": {"type": "array"},
                "candidate": {"type": "array"},
            },
        },
    },
    {
        "name": "render_test_audit_report",
        "description": "Render a Markdown pytest quality rollup and regression-risk report.",
        "inputSchema": {
            "type": "object",
            "required": ["suites"],
            "properties": {
                "suites": {"type": "array"},
                "min_tests": {"type": "integer"},
                "title": {"type": "string"},
            },
        },
    },
]


def _decorator_marker_name(dec: ast.expr) -> str:
    node = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(node, ast.Attribute):
        return node.attr.lower()
    if isinstance(node, ast.Name):
        return node.id.lower()
    return ""


def _inspect_source(source: str, source_loc: int = 0, plugin_id: str | None = None) -> dict[str, Any]:
    if not isinstance(source, str) or not source.strip():
        raise ValueError("'source' must be a non-empty Python test source string.")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError(f"Python syntax error at line {exc.lineno}: {exc.msg}")

    test_count = 0
    assert_count = 0
    tautology_count = 0
    skip_count = 0
    xfail_count = 0
    zero_assert_tests: list[str] = []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            test_count += 1
            fn_asserts = 0
            for sub in ast.walk(node):
                if isinstance(sub, ast.Assert):
                    assert_count += 1
                    fn_asserts += 1
                    if isinstance(sub.test, ast.Constant) and bool(sub.test.value) is True:
                        tautology_count += 1
            if fn_asserts == 0:
                zero_assert_tests.append(node.name)
            for dec in node.decorator_list:
                mname = _decorator_marker_name(dec)
                if mname in {"skip", "skipif"}:
                    skip_count += 1
                elif mname == "xfail":
                    xfail_count += 1

    # Also catch runtime pytest.skip() calls (excluding pytest.mark.skip decorators)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for sub in ast.walk(node):
                if (
                    isinstance(sub, ast.Call)
                    and isinstance(sub.func, ast.Attribute)
                    and sub.func.attr == "skip"
                    and isinstance(sub.func.value, ast.Name)
                    and sub.func.value.id == "pytest"
                ):
                    skip_count += 1

    has_cli_check = ("--list-tools" in source) or ("main(" in source)
    has_error_check = ('["ok"] is False' in source) or ('== False' in source) or ('"error"' in source)
    test_loc = sum(1 for ln in source.splitlines() if ln.strip() and not ln.strip().startswith("#"))
    asserts_per_test = round(assert_count / max(1, test_count), 2)
    tests_per_100_loc = round(100.0 * test_count / source_loc, 2) if source_loc > 0 else None

    return {
        "plugin_id": plugin_id,
        "test_count": test_count,
        "assertion_count": assert_count,
        "tautology_count": tautology_count,
        "skip_count": skip_count,
        "xfail_count": xfail_count,
        "zero_assert_tests": zero_assert_tests,
        "asserts_per_test": asserts_per_test,
        "test_loc": test_loc,
        "source_loc": source_loc,
        "tests_per_100_loc": tests_per_100_loc,
        "has_cli_check": has_cli_check,
        "has_error_check": has_error_check,
    }


def _normalize_suites(raw_suites: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_suites, list):
        raise ValueError("'suites' must be a list.")
    results: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw_suites):
        if not isinstance(entry, dict):
            raise ValueError(f"Suite #{idx} must be an object.")
        pid = str(entry.get("plugin_id") or entry.get("slug") or f"plugin-{idx + 1}").strip()
        src_loc = max(0, int(entry.get("source_loc", 0)))
        if "source" in entry and entry["source"] is not None:
            results.append(_inspect_source(str(entry["source"]), src_loc, pid))
        else:
            t_count = max(0, int(entry.get("test_count", 0)))
            a_count = max(0, int(entry.get("assertion_count", 0)))
            results.append(
                {
                    "plugin_id": pid,
                    "test_count": t_count,
                    "assertion_count": a_count,
                    "tautology_count": max(0, int(entry.get("tautology_count", 0))),
                    "skip_count": max(0, int(entry.get("skip_count", 0))),
                    "xfail_count": max(0, int(entry.get("xfail_count", 0))),
                    "zero_assert_tests": list(entry.get("zero_assert_tests") or []),
                    "asserts_per_test": round(a_count / max(1, t_count), 2),
                    "test_loc": max(0, int(entry.get("test_loc", 0))),
                    "source_loc": src_loc,
                    "tests_per_100_loc": round(100.0 * t_count / src_loc, 2) if src_loc > 0 else None,
                    "has_cli_check": bool(entry.get("has_cli_check", False)),
                    "has_error_check": bool(entry.get("has_error_check", False)),
                }
            )
    return results


def _rollup_metrics(suites: list[dict[str, Any]]) -> dict[str, Any]:
    count = len(suites)
    denom = max(1, count)
    total_tests = sum(s["test_count"] for s in suites)
    total_asserts = sum(s["assertion_count"] for s in suites)
    total_skips = sum(s["skip_count"] for s in suites)
    total_taut = sum(s["tautology_count"] for s in suites)
    cli_covered = sum(1 for s in suites if s["has_cli_check"])
    err_covered = sum(1 for s in suites if s["has_error_check"])
    total_src_loc = sum(s["source_loc"] for s in suites)
    return {
        "plugin_count": count,
        "total_tests": total_tests,
        "total_assertions": total_asserts,
        "total_skips": total_skips,
        "total_tautologies": total_taut,
        "avg_tests_per_plugin": round(total_tests / denom, 2),
        "avg_asserts_per_test": round(total_asserts / max(1, total_tests), 2),
        "cli_coverage_pct": round(100.0 * cli_covered / denom, 1),
        "error_check_coverage_pct": round(100.0 * err_covered / denom, 1),
        "tests_per_100_loc": round(100.0 * total_tests / total_src_loc, 2) if total_src_loc > 0 else None,
    }


def _tool_inspect_test_suite_ast(args: dict[str, Any]) -> dict[str, Any]:
    return _inspect_source(
        args.get("source", ""),
        source_loc=max(0, int(args.get("source_loc", 0))),
        plugin_id=str(args.get("plugin_id") or "").strip() or None,
    )


def _tool_compute_quality_rollup(args: dict[str, Any]) -> dict[str, Any]:
    suites = _normalize_suites(args.get("suites"))
    return {"suites": suites, "summary": _rollup_metrics(suites)}


def _tool_flag_regression_risks(args: dict[str, Any]) -> dict[str, Any]:
    suites = _normalize_suites(args.get("suites"))
    min_tests = max(1, int(args.get("min_tests", 8)))
    min_apt = float(args.get("min_asserts_per_test", 1.5))
    flagged: list[dict[str, Any]] = []

    for s in suites:
        reasons: list[str] = []
        if s["test_count"] < min_tests:
            reasons.append(f"low_test_count:{s['test_count']}<{min_tests}")
        if s["asserts_per_test"] < min_apt:
            reasons.append(f"low_assert_density:{s['asserts_per_test']}")
        if s["tautology_count"] > 0:
            reasons.append(f"tautology_asserts:{s['tautology_count']}")
        if s["skip_count"] > 0:
            reasons.append(f"skipped_tests:{s['skip_count']}")
        if s["zero_assert_tests"]:
            reasons.append(f"zero_assert_tests:{len(s['zero_assert_tests'])}")
        if not s["has_cli_check"]:
            reasons.append("missing_cli_check")
        if not s["has_error_check"]:
            reasons.append("missing_error_check")
        if reasons:
            severity = "high" if any(r.startswith(("tautology", "low_test_count", "skipped")) for r in reasons) else "medium"
            flagged.append({"plugin_id": s["plugin_id"], "severity": severity, "reasons": reasons})

    flagged.sort(key=lambda f: (0 if f["severity"] == "high" else 1, -len(f["reasons"]), f["plugin_id"]))
    return {
        "flagged": flagged,
        "summary": {
            "checked": len(suites),
            "flagged_count": len(flagged),
            "high_risk_count": sum(1 for f in flagged if f["severity"] == "high"),
            "clean_count": len(suites) - len(flagged),
        },
    }


def _tool_compare_wave_quality(args: dict[str, Any]) -> dict[str, Any]:
    base = _rollup_metrics(_normalize_suites(args.get("baseline")))
    cand = _rollup_metrics(_normalize_suites(args.get("candidate")))
    deltas = {
        "avg_tests_per_plugin": round(cand["avg_tests_per_plugin"] - base["avg_tests_per_plugin"], 2),
        "avg_asserts_per_test": round(cand["avg_asserts_per_test"] - base["avg_asserts_per_test"], 2),
        "cli_coverage_pct": round(cand["cli_coverage_pct"] - base["cli_coverage_pct"], 1),
        "total_skips": cand["total_skips"] - base["total_skips"],
        "total_tautologies": cand["total_tautologies"] - base["total_tautologies"],
    }
    regressed = deltas["avg_tests_per_plugin"] < 0 or deltas["total_tautologies"] > 0 or deltas["total_skips"] > 0
    return {"baseline": base, "candidate": cand, "deltas": deltas, "regressed": regressed}


def _tool_render_test_audit_report(args: dict[str, Any]) -> dict[str, Any]:
    rollup = _tool_compute_quality_rollup({"suites": args.get("suites")})
    risks = _tool_flag_regression_risks({"suites": args.get("suites"), "min_tests": args.get("min_tests", 8)})
    title = str(args.get("title") or "Plugin Test Suite Quality Report").strip()
    sm = rollup["summary"]
    lines = [
        f"# {title}",
        "",
        f"- Plugins audited: **{sm['plugin_count']}** | Tests: **{sm['total_tests']}** | Assertions: **{sm['total_assertions']}**",
        f"- Avg tests/plugin: **{sm['avg_tests_per_plugin']}** | Avg asserts/test: **{sm['avg_asserts_per_test']}**",
        f"- CLI coverage: **{sm['cli_coverage_pct']}%** | Skips: `{sm['total_skips']}` | Tautologies: `{sm['total_tautologies']}`",
        "",
        "## Regression Risk Findings",
        "",
    ]
    if risks["flagged"]:
        for item in risks["flagged"]:
            lines.append(f"- [{item['severity'].upper()}] `{item['plugin_id']}`: {', '.join(item['reasons'])}")
    else:
        lines.append("- All audited plugin test suites meet quality thresholds.")
    return {"markdown": "\n".join(lines) + "\n", "summary": sm, "flagged_count": risks["summary"]["flagged_count"]}


_DISPATCH = {
    "inspect_test_suite_ast": _tool_inspect_test_suite_ast,
    "compute_quality_rollup": _tool_compute_quality_rollup,
    "flag_regression_risks": _tool_flag_regression_risks,
    "compare_wave_quality": _tool_compare_wave_quality,
    "render_test_audit_report": _tool_render_test_audit_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="plugin-test-audit")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
