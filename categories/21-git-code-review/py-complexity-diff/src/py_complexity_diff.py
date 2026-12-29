"""PR Python AST complexity-delta and debt regression gate (pure stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-complexity-diff"

DEFAULT_GATE: dict[str, int] = {
    "max_cc_delta": 2,
    "max_nesting_delta": 1,
    "max_line_delta": 25,
    "max_new_cc": 10,
    "max_new_nesting": 4,
    "max_new_lines": 60,
}

BRANCH_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.ExceptHandler,
    ast.With,
    ast.AsyncWith,
    ast.IfExp,
    ast.Assert,
)

NESTING_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Try,
    ast.With,
    ast.AsyncWith,
    ast.Match,
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "measure_module_functions",
        "description": "Compute cyclomatic complexity, nesting depth, line count, and parameters for every function/method.",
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
        "name": "diff_complexity",
        "description": "Compare baseline and candidate Python sources to detect complexity and nesting regressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_source": {"type": "string"},
                "candidate_source": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["baseline_source", "candidate_source"],
        },
    },
    {
        "name": "check_complexity_gate",
        "description": "Enforce PR complexity-delta and new-function budget gates on baseline vs candidate sources.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_source": {"type": "string"},
                "candidate_source": {"type": "string"},
                "filename": {"type": "string"},
                "thresholds": {"type": "object"},
            },
            "required": ["baseline_source", "candidate_source"],
        },
    },
    {
        "name": "render_complexity_report",
        "description": "Render a Markdown complexity-delta and gate verdict report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_source": {"type": "string"},
                "candidate_source": {"type": "string"},
                "filename": {"type": "string"},
                "thresholds": {"type": "object"},
            },
            "required": ["baseline_source", "candidate_source"],
        },
    },
]


def _parse(source: str, filename: str = "<string>") -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("'source' must be a Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error at line {exc.lineno}: {exc.msg}") from exc


def _cyclomatic_complexity(func: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    cc = 1
    for node in ast.walk(func):
        if isinstance(node, BRANCH_NODES):
            cc += 1
        elif isinstance(node, ast.BoolOp):
            cc += max(0, len(node.values) - 1)
        elif isinstance(node, ast.comprehension):
            cc += 1 + len(node.ifs)
        elif isinstance(node, ast.match_case):
            cc += 1
    return cc


def _max_nesting_depth(stmts: list[ast.stmt], current: int = 0) -> int:
    deepest = current
    for stmt in stmts:
        if isinstance(stmt, NESTING_NODES):
            nxt = current + 1
            deepest = max(deepest, nxt)
            if isinstance(stmt, ast.If):
                deepest = max(deepest, _max_nesting_depth(stmt.body, nxt))
                # Treat elif as same nesting level as parent if.
                if len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.If):
                    deepest = max(deepest, _max_nesting_depth(stmt.orelse, current))
                elif stmt.orelse:
                    deepest = max(deepest, _max_nesting_depth(stmt.orelse, nxt))
            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                deepest = max(deepest, _max_nesting_depth(stmt.body, nxt))
                deepest = max(deepest, _max_nesting_depth(stmt.orelse, nxt))
            elif isinstance(stmt, ast.Try):
                deepest = max(deepest, _max_nesting_depth(stmt.body, nxt))
                for handler in stmt.handlers:
                    deepest = max(deepest, _max_nesting_depth(handler.body, nxt))
                deepest = max(deepest, _max_nesting_depth(stmt.orelse, nxt))
                deepest = max(deepest, _max_nesting_depth(stmt.finalbody, nxt))
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                deepest = max(deepest, _max_nesting_depth(stmt.body, nxt))
            elif isinstance(stmt, ast.Match):
                for case in stmt.cases:
                    deepest = max(deepest, _max_nesting_depth(case.body, nxt))
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            deepest = max(deepest, _max_nesting_depth(stmt.body, current))
    return deepest


def _param_count(func: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    total = len(func.args.posonlyargs) + len(func.args.args) + len(func.args.kwonlyargs)
    if func.args.vararg:
        total += 1
    if func.args.kwarg:
        total += 1
    return total


def _line_span(func: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    end = func.end_lineno or func.lineno
    return max(1, end - func.lineno + 1)


def measure_module_functions(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Measure complexity metrics for all top-level functions and class methods."""
    tree = _parse(source, filename=filename)
    items: list[dict[str, Any]] = []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            items.append(
                {
                    "name": node.name,
                    "kind": "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function",
                    "line": node.lineno,
                    "cyclomatic_complexity": _cyclomatic_complexity(node),
                    "max_nesting": _max_nesting_depth(node.body, 0),
                    "line_count": _line_span(node),
                    "param_count": _param_count(node),
                }
            )
        elif isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    items.append(
                        {
                            "name": f"{node.name}.{child.name}",
                            "kind": "method",
                            "line": child.lineno,
                            "cyclomatic_complexity": _cyclomatic_complexity(child),
                            "max_nesting": _max_nesting_depth(child.body, 0),
                            "line_count": _line_span(child),
                            "param_count": _param_count(child),
                        }
                    )

    total_cc = sum(item["cyclomatic_complexity"] for item in items)
    max_cc = max((item["cyclomatic_complexity"] for item in items), default=0)
    return {
        "filename": filename,
        "function_count": len(items),
        "total_cc": total_cc,
        "max_cc": max_cc,
        "functions": items,
    }


def diff_complexity(
    baseline_source: str,
    candidate_source: str,
    filename: str = "<string>",
) -> dict[str, Any]:
    """Compare complexity metrics between baseline and candidate module sources."""
    base = measure_module_functions(baseline_source, filename=f"{filename}@baseline")
    cand = measure_module_functions(candidate_source, filename=f"{filename}@candidate")
    base_map = {f["name"]: f for f in base["functions"]}
    cand_map = {f["name"]: f for f in cand["functions"]}

    regressed: list[dict[str, Any]] = []
    improved: list[dict[str, Any]] = []
    unchanged: list[str] = []
    added: list[dict[str, Any]] = []
    removed: list[str] = sorted(set(base_map) - set(cand_map))

    for name in sorted(set(cand_map) - set(base_map)):
        added.append(cand_map[name])

    for name in sorted(set(base_map) & set(cand_map)):
        bf = base_map[name]
        cf = cand_map[name]
        cc_d = cf["cyclomatic_complexity"] - bf["cyclomatic_complexity"]
        nest_d = cf["max_nesting"] - bf["max_nesting"]
        line_d = cf["line_count"] - bf["line_count"]
        param_d = cf["param_count"] - bf["param_count"]
        entry = {
            "name": name,
            "before_cc": bf["cyclomatic_complexity"],
            "after_cc": cf["cyclomatic_complexity"],
            "cc_delta": cc_d,
            "before_nesting": bf["max_nesting"],
            "after_nesting": cf["max_nesting"],
            "nesting_delta": nest_d,
            "before_lines": bf["line_count"],
            "after_lines": cf["line_count"],
            "line_delta": line_d,
            "param_delta": param_d,
        }
        if cc_d > 0 or nest_d > 0 or line_d > 10 or param_d > 1:
            regressed.append(entry)
        elif cc_d < 0 or nest_d < 0 or line_d < -5:
            improved.append(entry)
        else:
            unchanged.append(name)

    regressed.sort(key=lambda r: (-r["cc_delta"], -r["nesting_delta"], -r["line_delta"], r["name"]))
    return {
        "filename": filename,
        "total_cc_delta": cand["total_cc"] - base["total_cc"],
        "max_cc_delta": cand["max_cc"] - base["max_cc"],
        "regressed_count": len(regressed),
        "improved_count": len(improved),
        "added_count": len(added),
        "removed_count": len(removed),
        "regressed": regressed,
        "improved": improved,
        "added": added,
        "removed": removed,
        "unchanged": unchanged,
    }


def _merge_thresholds(overrides: dict[str, Any] | None) -> dict[str, int]:
    cfg = dict(DEFAULT_GATE)
    if not overrides:
        return cfg
    for key in DEFAULT_GATE:
        if key in overrides:
            val = int(overrides[key])
            if val < 0:
                raise ValueError(f"Threshold '{key}' must be non-negative.")
            cfg[key] = val
    return cfg


def check_complexity_gate(
    baseline_source: str,
    candidate_source: str,
    filename: str = "<string>",
    thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate complexity deltas and new functions against PR gate thresholds."""
    cfg = _merge_thresholds(thresholds)
    diff = diff_complexity(baseline_source, candidate_source, filename=filename)
    breaches: list[dict[str, Any]] = []

    for item in diff["regressed"]:
        if item["cc_delta"] > cfg["max_cc_delta"]:
            breaches.append(
                {
                    "name": item["name"],
                    "rule": "cc_delta_exceeded",
                    "value": item["cc_delta"],
                    "limit": cfg["max_cc_delta"],
                    "message": f"CC increased by +{item['cc_delta']} (limit +{cfg['max_cc_delta']}).",
                }
            )
        if item["nesting_delta"] > cfg["max_nesting_delta"]:
            breaches.append(
                {
                    "name": item["name"],
                    "rule": "nesting_delta_exceeded",
                    "value": item["nesting_delta"],
                    "limit": cfg["max_nesting_delta"],
                    "message": f"Nesting depth increased by +{item['nesting_delta']} (limit +{cfg['max_nesting_delta']}).",
                }
            )
        if item["line_delta"] > cfg["max_line_delta"]:
            breaches.append(
                {
                    "name": item["name"],
                    "rule": "line_delta_exceeded",
                    "value": item["line_delta"],
                    "limit": cfg["max_line_delta"],
                    "message": f"Line count grew by +{item['line_delta']} (limit +{cfg['max_line_delta']}).",
                }
            )

    for fn in diff["added"]:
        if fn["cyclomatic_complexity"] > cfg["max_new_cc"]:
            breaches.append(
                {
                    "name": fn["name"],
                    "rule": "new_function_cc",
                    "value": fn["cyclomatic_complexity"],
                    "limit": cfg["max_new_cc"],
                    "message": f"New function CC={fn['cyclomatic_complexity']} exceeds cap {cfg['max_new_cc']}.",
                }
            )
        if fn["max_nesting"] > cfg["max_new_nesting"]:
            breaches.append(
                {
                    "name": fn["name"],
                    "rule": "new_function_nesting",
                    "value": fn["max_nesting"],
                    "limit": cfg["max_new_nesting"],
                    "message": f"New function nesting={fn['max_nesting']} exceeds cap {cfg['max_new_nesting']}.",
                }
            )
        if fn["line_count"] > cfg["max_new_lines"]:
            breaches.append(
                {
                    "name": fn["name"],
                    "rule": "new_function_lines",
                    "value": fn["line_count"],
                    "limit": cfg["max_new_lines"],
                    "message": f"New function lines={fn['line_count']} exceeds cap {cfg['max_new_lines']}.",
                }
            )

    return {
        "filename": filename,
        "passed": len(breaches) == 0,
        "breach_count": len(breaches),
        "total_cc_delta": diff["total_cc_delta"],
        "thresholds": cfg,
        "breaches": breaches,
    }


def render_complexity_report(
    baseline_source: str,
    candidate_source: str,
    filename: str = "<string>",
    thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a Markdown PR complexity delta and gate verdict report."""
    diff = diff_complexity(baseline_source, candidate_source, filename=filename)
    gate = check_complexity_gate(baseline_source, candidate_source, filename=filename, thresholds=thresholds)

    lines = [
        f"# Complexity Delta Report: {filename}",
        "",
        f"- Gate verdict: **{'PASS' if gate['passed'] else 'FAIL'}** ({gate['breach_count']} breach(es))",
        f"- Total CC delta: **{diff['total_cc_delta']:+d}**",
        f"- Regressed: **{diff['regressed_count']}**, Improved: **{diff['improved_count']}**, Added: **{diff['added_count']}**, Removed: **{diff['removed_count']}**",
        "",
    ]
    if diff["regressed"]:
        lines.append("## Regressed Functions / 退化函数")
        lines.append("")
        lines.append("| Function | CC (before -> after) | Nesting Delta | Lines Delta |")
        lines.append("| --- | --- | ---: | ---: |")
        for item in diff["regressed"]:
            lines.append(
                f"| `{item['name']}` | {item['before_cc']} -> {item['after_cc']} ({item['cc_delta']:+d}) | {item['nesting_delta']:+d} | {item['line_delta']:+d} |"
            )
        lines.append("")

    if gate["breaches"]:
        lines.append("## Gate Breaches / 门禁拦截项")
        lines.append("")
        for breach in gate["breaches"]:
            lines.append(f"- **`{breach['name']}`** ({breach['rule']}): {breach['message']}")

    return {
        "filename": filename,
        "passed": gate["passed"],
        "total_cc_delta": diff["total_cc_delta"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for py-complexity-diff."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "measure_module_functions":
        return measure_module_functions(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
        )
    if name == "diff_complexity":
        return diff_complexity(
            baseline_source=args.get("baseline_source", ""),
            candidate_source=args.get("candidate_source", ""),
            filename=str(args.get("filename", "<string>")),
        )
    if name == "check_complexity_gate":
        return check_complexity_gate(
            baseline_source=args.get("baseline_source", ""),
            candidate_source=args.get("candidate_source", ""),
            filename=str(args.get("filename", "<string>")),
            thresholds=args.get("thresholds"),
        )
    if name == "render_complexity_report":
        return render_complexity_report(
            baseline_source=args.get("baseline_source", ""),
            candidate_source=args.get("candidate_source", ""),
            filename=str(args.get("filename", "<string>")),
            thresholds=args.get("thresholds"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="py_complexity_diff", description="Python complexity delta gate CLI")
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
