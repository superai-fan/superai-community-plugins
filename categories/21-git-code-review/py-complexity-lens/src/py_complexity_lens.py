"""Python AST Complexity & Smell Reviewer (py-complexity-lens).

Pure Python 3.12 stdlib static analyzer using ast.parse only:
- McCabe cyclomatic complexity and Sonar-style cognitive complexity
- Halstead metrics and normalized SEI maintainability index
- Structural smell detection (nesting, params, long functions, duplicate branches,
  mutable defaults, silent exception handlers, excessive returns)
- Prioritized Markdown review report builder
"""

from __future__ import annotations

import argparse
import ast
import json
import math
from typing import Any

PLUGIN_ID = "superai-py-complexity-lens"


def _parse_source(source: str, filename: str = "<input>") -> ast.Module:
    if not isinstance(source, str) or not source.strip():
        raise ValueError("'source' must be a non-empty Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Python syntax error at line {exc.lineno}: {exc.msg}") from exc


def _count_sloc(source: str) -> int:
    count = 0
    for line in source.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            count += 1
    return count


def _count_node_sloc(node: ast.AST, lines: list[str]) -> int:
    start = getattr(node, "lineno", 1)
    end = getattr(node, "end_lineno", start) or start
    sloc = 0
    for line in lines[max(0, start - 1) : end]:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            sloc += 1
    return sloc


def _complexity_grade(cyclomatic: int) -> str:
    if cyclomatic <= 5:
        return "A"
    if cyclomatic <= 10:
        return "B"
    if cyclomatic <= 20:
        return "C"
    if cyclomatic <= 30:
        return "D"
    if cyclomatic <= 40:
        return "E"
    return "F"


def _count_parameters(args: ast.arguments) -> int:
    total = len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs)
    if args.vararg is not None:
        total += 1
    if args.kwarg is not None:
        total += 1
    if args.args and args.args[0].arg in {"self", "cls"}:
        total = max(0, total - 1)
    return total


def _cyclomatic_complexity(node: ast.AST) -> int:
    score = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.While, ast.For, ast.AsyncFor, ast.ExceptHandler, ast.IfExp)):
            score += 1
        elif isinstance(child, ast.With) or isinstance(child, ast.AsyncWith):
            score += max(1, len(child.items)) - 1
        elif isinstance(child, ast.BoolOp):
            score += max(1, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            score += 1 + len(child.ifs)
        elif isinstance(child, ast.Assert):
            score += 1
        elif hasattr(ast, "MatchCase") and isinstance(child, ast.MatchCase):
            score += 1
    return score


def _cognitive_and_nesting(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[int, int]:
    total = 0
    max_depth = 0

    def walk_body(stmts: list[ast.stmt], depth: int, is_else_if: bool = False) -> None:
        nonlocal total, max_depth
        for stmt in stmts:
            if isinstance(stmt, ast.If):
                if is_else_if:
                    total += 1
                    cur_depth = depth
                else:
                    total += 1 + depth
                    cur_depth = depth + 1
                    max_depth = max(max_depth, cur_depth)
                for expr in ast.walk(stmt.test):
                    if isinstance(expr, ast.BoolOp):
                        total += max(1, len(expr.values) - 1)
                walk_body(stmt.body, cur_depth)
                if stmt.orelse:
                    if len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.If):
                        walk_body(stmt.orelse, cur_depth - 1 if is_else_if else depth, is_else_if=True)
                    else:
                        total += 1
                        walk_body(stmt.orelse, cur_depth)
            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                total += 1 + depth
                cur_depth = depth + 1
                max_depth = max(max_depth, cur_depth)
                walk_body(stmt.body, cur_depth)
                if stmt.orelse:
                    total += 1
                    walk_body(stmt.orelse, cur_depth)
            elif isinstance(stmt, ast.Try):
                walk_body(stmt.body, depth)
                for handler in stmt.handlers:
                    total += 1 + depth
                    cur_depth = depth + 1
                    max_depth = max(max_depth, cur_depth)
                    walk_body(handler.body, cur_depth)
                if stmt.orelse:
                    walk_body(stmt.orelse, depth)
                if stmt.finalbody:
                    walk_body(stmt.finalbody, depth)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                cur_depth = depth + 1
                max_depth = max(max_depth, cur_depth)
                walk_body(stmt.body, cur_depth)
            elif isinstance(stmt, ast.IfExp):
                total += 1 + depth
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            else:
                for child in ast.walk(stmt):
                    if isinstance(child, ast.IfExp):
                        total += 1 + depth
            is_else_if = False

    walk_body(node.body, 0)
    return total, max_depth


def _collect_functions(tree: ast.Module) -> list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    results: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                next_prefix = f"{prefix}{child.name}."
                visit(child, next_prefix)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qualname = f"{prefix}{child.name}"
                results.append((qualname, child))
                visit(child, f"{qualname}.")

    visit(tree, "")
    return results


def analyze_python_complexity(
    source: str,
    filename: str = "<input>",
    cyclomatic_threshold: int = 10,
    cognitive_threshold: int = 15,
) -> dict[str, Any]:
    """Compute per-function and module-level complexity metrics for Python source."""
    tree = _parse_source(source, filename=filename)
    lines = source.splitlines()
    functions_out: list[dict[str, Any]] = []

    for qualname, fn_node in _collect_functions(tree):
        cc = _cyclomatic_complexity(fn_node)
        cog, max_depth = _cognitive_and_nesting(fn_node)
        params = _count_parameters(fn_node.args)
        fn_sloc = _count_node_sloc(fn_node, lines)
        returns = sum(1 for n in ast.walk(fn_node) if isinstance(n, ast.Return))
        exceeds = cc > cyclomatic_threshold or cog > cognitive_threshold
        functions_out.append(
            {
                "name": qualname,
                "lineno": fn_node.lineno,
                "end_lineno": getattr(fn_node, "end_lineno", fn_node.lineno),
                "sloc": fn_sloc,
                "parameters": params,
                "returns": returns,
                "max_nesting": max_depth,
                "cyclomatic": cc,
                "cognitive": cog,
                "grade": _complexity_grade(cc),
                "exceeds_threshold": exceeds,
            }
        )

    functions_out.sort(key=lambda item: (-item["cyclomatic"], -item["cognitive"], item["lineno"]))
    module_cc = _cyclomatic_complexity(tree)
    avg_cc = round(sum(f["cyclomatic"] for f in functions_out) / len(functions_out), 2) if functions_out else float(module_cc)
    max_cc = max((f["cyclomatic"] for f in functions_out), default=module_cc)
    max_cog = max((f["cognitive"] for f in functions_out), default=0)

    return {
        "filename": filename,
        "sloc": _count_sloc(source),
        "function_count": len(functions_out),
        "module_cyclomatic": module_cc,
        "average_cyclomatic": avg_cc,
        "max_cyclomatic": max_cc,
        "max_cognitive": max_cog,
        "overall_grade": _complexity_grade(max_cc),
        "hotspots": [f["name"] for f in functions_out if f["exceeds_threshold"]],
        "functions": functions_out,
    }


def _halstead_counts(tree: ast.AST) -> tuple[dict[str, int], dict[str, int]]:
    operators: dict[str, int] = {}
    operands: dict[str, int] = {}

    def bump(bucket: dict[str, int], key: str) -> None:
        bucket[key] = bucket.get(key, 0) + 1

    for node in ast.walk(tree):
        if isinstance(node, (ast.BinOp, ast.UnaryOp, ast.BoolOp)):
            bump(operators, type(node.op).__name__)
        elif isinstance(node, ast.Compare):
            for op in node.ops:
                bump(operators, type(op).__name__)
        elif isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            bump(operators, "Assign")
        elif isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Return, ast.Raise, ast.With)):
            bump(operators, type(node).__name__)
        elif isinstance(node, ast.Call):
            bump(operators, "Call")
        elif isinstance(node, ast.Name):
            bump(operands, f"name:{node.id}")
        elif isinstance(node, ast.Constant):
            bump(operands, f"const:{type(node.value).__name__}:{node.value!r}")
    return operators, operands


def compute_maintainability_index(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Compute Halstead metrics and normalized Maintainability Index (0..100)."""
    tree = _parse_source(source, filename=filename)
    operators, operands = _halstead_counts(tree)
    n1 = len(operators)
    n2 = len(operands)
    big_n1 = sum(operators.values())
    big_n2 = sum(operands.values())
    vocabulary = n1 + n2
    length = big_n1 + big_n2
    volume = length * math.log2(vocabulary) if vocabulary > 0 and length > 0 else 0.0
    difficulty = (n1 / 2.0) * (big_n2 / n2) if n2 > 0 else 0.0
    effort = difficulty * volume

    sloc = max(1, _count_sloc(source))
    cc = _cyclomatic_complexity(tree)
    raw_mi = 171.0
    if volume > 0:
        raw_mi -= 5.2 * math.log(volume)
    raw_mi -= 0.23 * cc
    raw_mi -= 16.2 * math.log(sloc)
    normalized_mi = max(0.0, min(100.0, (raw_mi * 100.0) / 171.0))

    if normalized_mi >= 65.0:
        rank = "A"
        label = "high"
    elif normalized_mi >= 40.0:
        rank = "B"
        label = "moderate"
    else:
        rank = "C"
        label = "low"

    return {
        "filename": filename,
        "sloc": sloc,
        "cyclomatic": cc,
        "halstead": {
            "distinct_operators": n1,
            "distinct_operands": n2,
            "total_operators": big_n1,
            "total_operands": big_n2,
            "vocabulary": vocabulary,
            "length": length,
            "volume": round(volume, 2),
            "difficulty": round(difficulty, 2),
            "effort": round(effort, 2),
        },
        "maintainability_index": round(normalized_mi, 2),
        "rank": rank,
        "maintainability": label,
    }


def _collect_if_chain_branches(node: ast.If) -> list[tuple[int, str]]:
    branches: list[tuple[int, str]] = []
    cur: ast.If | None = node
    while cur is not None:
        signature = "|".join(ast.dump(stmt, include_attributes=False) for stmt in cur.body)
        branches.append((cur.lineno, signature))
        if len(cur.orelse) == 1 and isinstance(cur.orelse[0], ast.If):
            cur = cur.orelse[0]
        else:
            if cur.orelse:
                else_sig = "|".join(ast.dump(stmt, include_attributes=False) for stmt in cur.orelse)
                branches.append((cur.orelse[0].lineno, else_sig))
            cur = None
    return branches


def detect_code_smells(
    source: str,
    filename: str = "<input>",
    max_nesting: int = 4,
    max_params: int = 5,
    max_function_lines: int = 50,
    max_returns: int = 5,
) -> dict[str, Any]:
    """Detect common Python structural and maintainability code smells via AST."""
    tree = _parse_source(source, filename=filename)
    lines = source.splitlines()
    smells: list[dict[str, Any]] = []

    for qualname, fn_node in _collect_functions(tree):
        _, depth = _cognitive_and_nesting(fn_node)
        params = _count_parameters(fn_node.args)
        fn_sloc = _count_node_sloc(fn_node, lines)
        returns = sum(1 for n in ast.walk(fn_node) if isinstance(n, ast.Return))

        if depth > max_nesting:
            smells.append(
                {
                    "rule": "deep_nesting",
                    "severity": "warning",
                    "symbol": qualname,
                    "line": fn_node.lineno,
                    "detail": f"Nesting depth {depth} exceeds limit {max_nesting}.",
                }
            )
        if params > max_params:
            smells.append(
                {
                    "rule": "too_many_parameters",
                    "severity": "warning",
                    "symbol": qualname,
                    "line": fn_node.lineno,
                    "detail": f"Parameter count {params} exceeds limit {max_params}.",
                }
            )
        if fn_sloc > max_function_lines:
            smells.append(
                {
                    "rule": "long_function",
                    "severity": "warning",
                    "symbol": qualname,
                    "line": fn_node.lineno,
                    "detail": f"Function spans {fn_sloc} non-blank lines (limit {max_function_lines}).",
                }
            )
        if returns > max_returns:
            smells.append(
                {
                    "rule": "excessive_returns",
                    "severity": "info",
                    "symbol": qualname,
                    "line": fn_node.lineno,
                    "detail": f"Function has {returns} return statements (limit {max_returns}).",
                }
            )
        all_defaults = list(fn_node.args.defaults) + [d for d in fn_node.args.kw_defaults if d is not None]
        for default in all_defaults:
            if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                smells.append(
                    {
                        "rule": "mutable_default_arg",
                        "severity": "error",
                        "symbol": qualname,
                        "line": fn_node.lineno,
                        "detail": f"Mutable default argument ({type(default).__name__}) risks shared state.",
                    }
                )

    visited_if_nodes: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            is_pass_only = len(node.body) == 1 and isinstance(node.body[0], ast.Pass)
            if node.type is None:
                smells.append(
                    {
                        "rule": "bare_except",
                        "severity": "error",
                        "symbol": "<handler>",
                        "line": node.lineno,
                        "detail": "Bare except catches system exits and keyboard interrupts.",
                    }
                )
            elif is_pass_only:
                smells.append(
                    {
                        "rule": "silent_except_handler",
                        "severity": "warning",
                        "symbol": "<handler>",
                        "line": node.lineno,
                        "detail": "Exception handler silently discards errors with pass.",
                    }
                )
        elif isinstance(node, ast.If) and id(node) not in visited_if_nodes:
            branches = _collect_if_chain_branches(node)
            cur: ast.If | None = node
            while cur is not None:
                visited_if_nodes.add(id(cur))
                if len(cur.orelse) == 1 and isinstance(cur.orelse[0], ast.If):
                    cur = cur.orelse[0]
                else:
                    cur = None
            seen_sigs: dict[str, int] = {}
            for line_no, sig in branches:
                if sig in seen_sigs:
                    smells.append(
                        {
                            "rule": "duplicate_branch",
                            "severity": "warning",
                            "symbol": "<branch>",
                            "line": line_no,
                            "detail": f"Branch body duplicates earlier branch at line {seen_sigs[sig]}.",
                        }
                    )
                else:
                    seen_sigs[sig] = line_no

    smells.sort(key=lambda item: ({"error": 0, "warning": 1, "info": 2}.get(item["severity"], 3), item["line"]))
    counts = {"error": 0, "warning": 0, "info": 0}
    for smell in smells:
        counts[smell["severity"]] = counts.get(smell["severity"], 0) + 1

    return {
        "filename": filename,
        "total_smells": len(smells),
        "severity_counts": counts,
        "smells": smells,
    }


def generate_review_report(
    source: str,
    filename: str = "<input>",
    cyclomatic_threshold: int = 10,
    cognitive_threshold: int = 15,
) -> dict[str, Any]:
    """Generate a combined complexity, maintainability, and smell review report."""
    complexity = analyze_python_complexity(
        source,
        filename=filename,
        cyclomatic_threshold=cyclomatic_threshold,
        cognitive_threshold=cognitive_threshold,
    )
    mi = compute_maintainability_index(source, filename=filename)
    smells = detect_code_smells(source, filename=filename)

    if smells["severity_counts"]["error"] > 0 or complexity["max_cyclomatic"] > 20 or mi["maintainability_index"] < 40.0:
        verdict = "request_changes"
    elif smells["severity_counts"]["warning"] > 0 or complexity["hotspots"] or mi["maintainability_index"] < 65.0:
        verdict = "comment"
    else:
        verdict = "approve"

    md_lines = [
        f"## Static Review Report: `{filename}`",
        "",
        f"- **Verdict**: `{verdict}`",
        f"- **Overall Grade**: `{complexity['overall_grade']}` (max cyclomatic: {complexity['max_cyclomatic']}, max cognitive: {complexity['max_cognitive']})",
        f"- **Maintainability Index**: `{mi['maintainability_index']}` ({mi['maintainability']}, rank `{mi['rank']}`)",
        f"- **Smells**: {smells['total_smells']} (errors: {smells['severity_counts']['error']}, warnings: {smells['severity_counts']['warning']}, info: {smells['severity_counts']['info']})",
    ]
    if complexity["hotspots"]:
        md_lines.extend(["", "### Complexity Hotspots"])
        for fn in complexity["functions"]:
            if fn["exceeds_threshold"]:
                md_lines.append(
                    f"- `{fn['name']}` (L{fn['lineno']}): cyclomatic={fn['cyclomatic']}, cognitive={fn['cognitive']}, nesting={fn['max_nesting']}"
                )
    if smells["smells"]:
        md_lines.extend(["", "### Code Smells"])
        for smell in smells["smells"]:
            md_lines.append(f"- [{smell['severity'].upper()}] `{smell['rule']}` (L{smell['line']}): {smell['detail']}")

    return {
        "filename": filename,
        "verdict": verdict,
        "complexity": complexity,
        "maintainability": mi,
        "smells": smells,
        "markdown_report": "\n".join(md_lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_python_complexity",
        "description": "Compute McCabe cyclomatic and cognitive complexity metrics for Python source via AST.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
                "cyclomatic_threshold": {"type": "integer", "default": 10},
                "cognitive_threshold": {"type": "integer", "default": 15},
            },
            "required": ["source"],
        },
    },
    {
        "name": "compute_maintainability_index",
        "description": "Calculate Halstead metrics and normalized SEI Maintainability Index (0..100).",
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
        "name": "detect_code_smells",
        "description": "Detect deep nesting, too many params, long functions, mutable defaults, silent handlers, and duplicate branches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
                "max_nesting": {"type": "integer", "default": 4},
                "max_params": {"type": "integer", "default": 5},
                "max_function_lines": {"type": "integer", "default": 50},
                "max_returns": {"type": "integer", "default": 5},
            },
            "required": ["source"],
        },
    },
    {
        "name": "generate_review_report",
        "description": "Combine complexity, maintainability, and smell analysis into a prioritized Markdown review report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
                "cyclomatic_threshold": {"type": "integer", "default": 10},
                "cognitive_threshold": {"type": "integer", "default": 15},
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

    if name == "analyze_python_complexity":
        return analyze_python_complexity(
            source=args["source"],
            filename=str(args.get("filename", "<input>")),
            cyclomatic_threshold=int(args.get("cyclomatic_threshold", 10)),
            cognitive_threshold=int(args.get("cognitive_threshold", 15)),
        )
    if name == "compute_maintainability_index":
        return compute_maintainability_index(
            source=args["source"],
            filename=str(args.get("filename", "<input>")),
        )
    if name == "detect_code_smells":
        return detect_code_smells(
            source=args["source"],
            filename=str(args.get("filename", "<input>")),
            max_nesting=int(args.get("max_nesting", 4)),
            max_params=int(args.get("max_params", 5)),
            max_function_lines=int(args.get("max_function_lines", 50)),
            max_returns=int(args.get("max_returns", 5)),
        )
    if name == "generate_review_report":
        return generate_review_report(
            source=args["source"],
            filename=str(args.get("filename", "<input>")),
            cyclomatic_threshold=int(args.get("cyclomatic_threshold", 10)),
            cognitive_threshold=int(args.get("cognitive_threshold", 15)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Python AST Complexity & Smell Reviewer MCP plugin")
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
