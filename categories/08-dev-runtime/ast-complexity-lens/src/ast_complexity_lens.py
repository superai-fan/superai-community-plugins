"""Pure-stdlib offline Python AST code quality and complexity analyzer."""

from __future__ import annotations

import argparse
import ast
import json
import math
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-ast-complexity-lens"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_source",
        "description": "Analyze a single Python source string for complexity, Halstead-lite, smells, cohesion, and hotspots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Python source code text."},
                "filename": {"type": "string", "description": "Optional logical filename label."},
                "max_complexity": {"type": "integer", "description": "Threshold for cyclomatic complexity warnings."},
                "max_nesting": {"type": "integer", "description": "Threshold for nesting depth warnings."},
            },
            "required": ["source"],
        },
    },
    {
        "name": "analyze_files",
        "description": "Analyze multiple Python sources and return aggregate metrics plus cross-file hotspot ranking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "object",
                    "description": "Mapping of logical filename to Python source text.",
                },
                "max_complexity": {"type": "integer"},
                "max_nesting": {"type": "integer"},
                "top_n": {"type": "integer"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "rank_hotspots",
        "description": "Rank functions across multiple Python files using configurable complexity hotspot weights.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "top_n": {"type": "integer"},
                "weights": {
                    "type": "object",
                    "description": "Optional weights for complexity, cognitive, params, and length.",
                },
            },
            "required": ["files"],
        },
    },
    {
        "name": "check_cohesion",
        "description": "Compute class cohesion (LCOM-lite and connected components) for a Python source.",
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
        "name": "detect_code_smells",
        "description": "Detect dead branches, unreachable code, unused imports, long functions, and empty exception handlers.",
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

_DEFAULT_WEIGHTS: dict[str, float] = {
    "complexity": 4.0,
    "cognitive": 2.5,
    "params": 2.0,
    "length": 0.35,
}

_NESTING_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Try,
    ast.With,
    ast.AsyncWith,
    ast.Match,
)

_TERMINATOR_NODES = (ast.Return, ast.Raise, ast.Break, ast.Continue)


def _parse_module(source: str, filename: str) -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError in {filename} at line {exc.lineno}: {exc.msg}") from exc


def _count_params(args: ast.arguments) -> int:
    total = len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs)
    if args.vararg is not None:
        total += 1
    if args.kwarg is not None:
        total += 1
    return total


def _halstead_lite(node: ast.AST) -> dict[str, Any]:
    operators: list[str] = []
    operands: list[str] = []
    for child in ast.walk(node):
        if isinstance(child, (ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.AugAssign)):
            operators.append(type(child.op).__name__)
        elif isinstance(child, ast.Compare):
            operators.extend(type(op).__name__ for op in child.ops)
        elif isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Return, ast.Raise, ast.Assign, ast.AnnAssign)):
            operators.append(type(child).__name__)
        elif isinstance(child, ast.Name):
            operands.append(child.id)
        elif isinstance(child, ast.Constant):
            operands.append(repr(child.value))
        elif isinstance(child, ast.Attribute):
            operands.append(child.attr)
    n1 = len(set(operators))
    n2 = len(set(operands))
    cap_n1 = len(operators)
    cap_n2 = len(operands)
    vocab = n1 + n2
    length = cap_n1 + cap_n2
    volume = round(length * math.log2(vocab), 2) if vocab > 1 and length > 0 else 0.0
    difficulty = round((n1 / 2.0) * (cap_n2 / n2), 2) if n2 > 0 else 0.0
    effort = round(volume * difficulty, 2)
    return {
        "distinct_operators": n1,
        "distinct_operands": n2,
        "total_operators": cap_n1,
        "total_operands": cap_n2,
        "vocabulary": vocab,
        "length": length,
        "volume": volume,
        "difficulty": difficulty,
        "effort": effort,
    }


def _count_expr_complexity(expr: ast.AST | None, depth: int) -> tuple[int, int]:
    """Count extra cyclomatic and cognitive complexity inside an expression node."""
    if expr is None:
        return 0, 0
    cc_add = 0
    cog_add = 0
    for sub in ast.walk(expr):
        if isinstance(sub, ast.BoolOp):
            extra = max(0, len(sub.values) - 1)
            cc_add += extra
            cog_add += extra
        elif isinstance(sub, ast.IfExp):
            cc_add += 1
            cog_add += 1 + depth
        elif isinstance(sub, ast.comprehension):
            cc_add += 1 + len(sub.ifs)
            cog_add += 1 if sub.ifs else 0
    return cc_add, cog_add


def _compute_complexity(func_node: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, int]:
    cc = 1
    cognitive = 0
    max_depth = 0
    returns = 0

    def walk_if(node: ast.If, depth: int, is_elif: bool = False) -> None:
        nonlocal cc, cognitive, max_depth
        cc += 1
        cognitive += 1 if is_elif else (1 + depth)
        e_cc, e_cog = _count_expr_complexity(node.test, depth)
        cc += e_cc
        cognitive += e_cog
        max_depth = max(max_depth, depth + 1)
        walk_body(node.body, depth + 1)
        if node.orelse:
            if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
                walk_if(node.orelse[0], depth, is_elif=True)
            else:
                cognitive += 1
                walk_body(node.orelse, depth + 1)

    def walk_body(stmts: list[ast.stmt], depth: int) -> None:
        nonlocal cc, cognitive, max_depth, returns
        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(stmt, ast.Return):
                returns += 1
            if isinstance(stmt, ast.If):
                walk_if(stmt, depth, is_elif=False)
                continue
            if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                cc += 1
                cognitive += 1 + depth
                expr = stmt.test if isinstance(stmt, ast.While) else stmt.iter
                e_cc, e_cog = _count_expr_complexity(expr, depth)
                cc += e_cc
                cognitive += e_cog
                max_depth = max(max_depth, depth + 1)
                walk_body(stmt.body, depth + 1)
                if stmt.orelse:
                    walk_body(stmt.orelse, depth + 1)
                continue
            if isinstance(stmt, ast.Try):
                for handler in stmt.handlers:
                    cc += 1
                    cognitive += 1 + depth
                    max_depth = max(max_depth, depth + 1)
                    walk_body(handler.body, depth + 1)
                walk_body(stmt.body, depth)
                walk_body(stmt.orelse, depth)
                walk_body(stmt.finalbody, depth)
                continue
            if isinstance(stmt, (ast.With, ast.AsyncWith)):
                max_depth = max(max_depth, depth + 1)
                walk_body(stmt.body, depth + 1)
                continue
            if isinstance(stmt, ast.Match):
                for case in stmt.cases:
                    cc += 1
                    cognitive += 1 + depth
                    e_cc, e_cog = _count_expr_complexity(case.guard, depth)
                    cc += e_cc
                    cognitive += e_cog
                    max_depth = max(max_depth, depth + 1)
                    walk_body(case.body, depth + 1)
                continue
            e_cc, e_cog = _count_expr_complexity(stmt, depth)
            cc += e_cc
            cognitive += e_cog

    walk_body(func_node.body, 0)
    return {
        "cyclomatic": cc,
        "cognitive": cognitive,
        "max_nesting": max_depth,
        "returns": returns,
    }


def _recommend_for_function(metrics: dict[str, Any], max_complexity: int, max_nesting: int) -> list[str]:
    recs: list[str] = []
    if metrics["cyclomatic"] > max_complexity:
        recs.append("extract_helper: split branching paths into focused helper functions")
    if metrics["max_nesting"] > max_nesting:
        recs.append("guard_clause: invert conditions to use early returns and flatten nesting")
    if metrics["params"] > 5:
        recs.append("parameter_object: group related parameters into a dataclass or config mapping")
    if metrics["lines"] > 50:
        recs.append("decompose_function: break long procedural body into cohesive pipeline steps")
    if metrics["cognitive"] > max_complexity * 1.5:
        recs.append("simplify_boolean: extract named predicate variables for complex conditions")
    return recs


def _analyze_function_node(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    filename: str,
    qualname: str,
    max_complexity: int,
    max_nesting: int,
) -> dict[str, Any]:
    comp = _compute_complexity(node)
    halstead = _halstead_lite(node)
    start_line = node.lineno
    end_line = node.end_lineno or start_line
    lines = max(1, end_line - start_line + 1)
    params = _count_params(node.args)
    entry: dict[str, Any] = {
        "filename": filename,
        "name": node.name,
        "qualname": qualname,
        "lineno": start_line,
        "end_lineno": end_line,
        "lines": lines,
        "params": params,
        "is_async": isinstance(node, ast.AsyncFunctionDef),
        "cyclomatic": comp["cyclomatic"],
        "cognitive": comp["cognitive"],
        "max_nesting": comp["max_nesting"],
        "returns": comp["returns"],
        "halstead": halstead,
    }
    entry["recommendations"] = _recommend_for_function(entry, max_complexity, max_nesting)
    return entry


def _collect_functions(tree: ast.Module, filename: str, max_complexity: int, max_nesting: int) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []

    def visit(body: list[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qn = f"{prefix}.{node.name}" if prefix else node.name
                results.append(_analyze_function_node(node, filename, qn, max_complexity, max_nesting))
                visit(node.body, qn)
            elif isinstance(node, ast.ClassDef):
                qn = f"{prefix}.{node.name}" if prefix else node.name
                visit(node.body, qn)

    visit(tree.body, "")
    return results


def _find_unused_imports(tree: ast.Module) -> list[dict[str, Any]]:
    imported: dict[str, int] = {}
    all_exports: set[str] = set()
    used_names: set[str] = set()

    for node in tree.body:
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
            continue
        for sub in ast.walk(node):
            if isinstance(sub, ast.Import):
                for alias in sub.names:
                    bound = alias.asname or alias.name.split(".", 1)[0]
                    if bound != "*":
                        imported[bound] = sub.lineno
            elif isinstance(sub, ast.ImportFrom):
                if sub.module == "__future__":
                    continue
                for alias in sub.names:
                    if alias.name == "*":
                        continue
                    bound = alias.asname or alias.name
                    imported[bound] = sub.lineno
            elif isinstance(sub, ast.Assign):
                for tgt in sub.targets:
                    if isinstance(tgt, ast.Name) and tgt.id == "__all__":
                        if isinstance(sub.value, (ast.List, ast.Tuple, ast.Set)):
                            for elt in sub.value.elts:
                                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                    all_exports.add(elt.value)
            elif isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
                used_names.add(sub.id)
            elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                for token in sub.value.replace("[", " ").replace("]", " ").replace(",", " ").replace("|", " ").split():
                    cleaned = token.strip()
                    if cleaned.isidentifier():
                        used_names.add(cleaned)

    unused: list[dict[str, Any]] = []
    for name, lineno in sorted(imported.items(), key=lambda kv: kv[1]):
        if name not in used_names and name not in all_exports and not name.startswith("_"):
            unused.append({"kind": "unused_import", "name": name, "lineno": lineno, "severity": "low"})
    return unused


def _find_structural_smells(tree: ast.Module) -> list[dict[str, Any]]:
    smells: list[dict[str, Any]] = []

    def check_block(stmts: list[ast.stmt]) -> None:
        terminated = False
        for stmt in stmts:
            if terminated:
                smells.append({
                    "kind": "unreachable_code",
                    "lineno": stmt.lineno,
                    "severity": "medium",
                    "message": f"Statement after terminator at line {stmt.lineno} is unreachable",
                })
                terminated = False
            if isinstance(stmt, _TERMINATOR_NODES):
                terminated = True
            if isinstance(stmt, ast.If):
                if isinstance(stmt.test, ast.Constant) and isinstance(stmt.test.value, bool):
                    label = "always_true_branch" if stmt.test.value else "dead_branch"
                    smells.append({
                        "kind": label,
                        "lineno": stmt.lineno,
                        "severity": "medium",
                        "message": f"Constant boolean condition `if {stmt.test.value}:` at line {stmt.lineno}",
                    })
                check_block(stmt.body)
                check_block(stmt.orelse)
            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                if isinstance(stmt, ast.While) and isinstance(stmt.test, ast.Constant) and stmt.test.value is False:
                    smells.append({
                        "kind": "dead_branch",
                        "lineno": stmt.lineno,
                        "severity": "medium",
                        "message": f"Constant `while False:` loop at line {stmt.lineno} never executes",
                    })
                check_block(stmt.body)
                check_block(stmt.orelse)
            elif isinstance(stmt, ast.Try):
                check_block(stmt.body)
                check_block(stmt.orelse)
                check_block(stmt.finalbody)
                for handler in stmt.handlers:
                    is_empty = len(handler.body) == 1 and isinstance(handler.body[0], ast.Pass)
                    if is_empty:
                        is_broad = handler.type is None or (
                            isinstance(handler.type, ast.Name) and handler.type.id in ("Exception", "BaseException")
                        )
                        smells.append({
                            "kind": "empty_except_handler",
                            "lineno": handler.lineno,
                            "severity": "high" if is_broad else "medium",
                            "message": f"Empty except handler at line {handler.lineno}",
                        })
                    check_block(handler.body)
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.With, ast.AsyncWith)):
                check_block(stmt.body)
            elif isinstance(stmt, ast.Match):
                for case in stmt.cases:
                    check_block(case.body)

    check_block(tree.body)
    return smells


def _connected_components(adj: dict[str, set[str]]) -> int:
    visited: set[str] = set()
    components = 0
    for node in adj:
        if node in visited:
            continue
        components += 1
        stack = [node]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            stack.extend(adj[cur] - visited)
    return components


def _analyze_class_cohesion(tree: ast.Module, filename: str) -> list[dict[str, Any]]:
    reports: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        method_attrs: dict[str, set[str]] = {}
        for item in node.body:
            if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            self_name = item.args.args[0].arg if item.args.args else "self"
            attrs: set[str] = set()
            for sub in ast.walk(item):
                if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id == self_name:
                    if not sub.attr.startswith("__"):
                        attrs.add(sub.attr)
            method_attrs[item.name] = attrs
        methods = list(method_attrs.keys())
        adj: dict[str, set[str]] = {m: set() for m in methods}
        shared_pairs = 0
        total_pairs = 0
        for i in range(len(methods)):
            for j in range(i + 1, len(methods)):
                total_pairs += 1
                m1, m2 = methods[i], methods[j]
                if method_attrs[m1] & method_attrs[m2]:
                    shared_pairs += 1
                    adj[m1].add(m2)
                    adj[m2].add(m1)
        all_attrs = sorted({a for s in method_attrs.values() for a in s})
        lcom4 = _connected_components(adj) if methods else 0
        tcc = round(shared_pairs / total_pairs, 3) if total_pairs > 0 else 1.0
        reports.append({
            "filename": filename,
            "class_name": node.name,
            "lineno": node.lineno,
            "method_count": len(methods),
            "attribute_count": len(all_attrs),
            "attributes": all_attrs,
            "lcom4_components": lcom4,
            "tight_class_cohesion": tcc,
            "low_cohesion_hint": len(methods) >= 3 and lcom4 >= 2 and tcc < 0.35,
        })
    return reports


def _hotspot_score(func: dict[str, Any], weights: dict[str, float]) -> float:
    return round(
        func["cyclomatic"] * weights["complexity"]
        + func["cognitive"] * weights["cognitive"]
        + func["params"] * weights["params"]
        + func["lines"] * weights["length"],
        2,
    )


def _maintainability_index(volume: float, cc_avg: float, loc: int) -> float:
    if loc <= 0:
        return 100.0
    vol_term = math.log(volume) if volume > 1.0 else 0.0
    raw = 171.0 - 5.2 * vol_term - 0.23 * cc_avg - 16.2 * math.log(loc)
    normalized = max(0.0, min(100.0, (raw * 100.0) / 171.0))
    return round(normalized, 2)


def analyze_source(
    source: str,
    filename: str = "<string>",
    max_complexity: int = 10,
    max_nesting: int = 4,
) -> dict[str, Any]:
    """Perform full AST analysis on a single Python source string."""
    tree = _parse_module(source, filename)
    lines = source.splitlines()
    code_lines = sum(1 for ln in lines if ln.strip() and not ln.strip().startswith("#"))
    functions = _collect_functions(tree, filename, max_complexity, max_nesting)
    cohesion = _analyze_class_cohesion(tree, filename)
    smells = _find_unused_imports(tree) + _find_structural_smells(tree)
    for fn in functions:
        if fn["lines"] > 50:
            smells.append({
                "kind": "long_function",
                "name": fn["qualname"],
                "lineno": fn["lineno"],
                "severity": "medium",
                "message": f"Function {fn['qualname']} spans {fn['lines']} lines",
            })
        if fn["params"] > 5:
            smells.append({
                "kind": "too_many_params",
                "name": fn["qualname"],
                "lineno": fn["lineno"],
                "severity": "low",
                "message": f"Function {fn['qualname']} accepts {fn['params']} parameters",
            })
    module_halstead = _halstead_lite(tree)
    avg_cc = round(sum(f["cyclomatic"] for f in functions) / len(functions), 2) if functions else 1.0
    max_cc = max((f["cyclomatic"] for f in functions), default=1)
    max_nest = max((f["max_nesting"] for f in functions), default=0)
    hotspots = sorted(
        [{**f, "hotspot_score": _hotspot_score(f, _DEFAULT_WEIGHTS)} for f in functions],
        key=lambda x: x["hotspot_score"],
        reverse=True,
    )
    return {
        "filename": filename,
        "summary": {
            "total_lines": len(lines),
            "code_lines": code_lines,
            "function_count": len(functions),
            "class_count": len(cohesion),
            "avg_complexity": avg_cc,
            "max_complexity": max_cc,
            "max_nesting": max_nest,
            "smell_count": len(smells),
            "maintainability_index": _maintainability_index(module_halstead["volume"], avg_cc, code_lines),
        },
        "module_halstead": module_halstead,
        "functions": functions,
        "classes": cohesion,
        "smells": smells,
        "hotspots": hotspots[:10],
    }


def _normalize_files(files: Any) -> dict[str, str]:
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object mapping filename to source")
    normalized: dict[str, str] = {}
    for k, v in files.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise ValueError("Each entry in files must map string filename to string source")
        normalized[k] = v
    return normalized


def analyze_files(
    files: dict[str, str],
    max_complexity: int = 10,
    max_nesting: int = 4,
    top_n: int = 10,
) -> dict[str, Any]:
    """Analyze multiple Python sources and aggregate complexity metrics."""
    mapping = _normalize_files(files)
    per_file: dict[str, dict[str, Any]] = {}
    all_hotspots: list[dict[str, Any]] = []
    all_smells: list[dict[str, Any]] = []
    total_funcs = 0
    total_classes = 0
    total_code_lines = 0

    for fname, src in mapping.items():
        res = analyze_source(src, filename=fname, max_complexity=max_complexity, max_nesting=max_nesting)
        per_file[fname] = res["summary"]
        total_funcs += res["summary"]["function_count"]
        total_classes += res["summary"]["class_count"]
        total_code_lines += res["summary"]["code_lines"]
        all_hotspots.extend(res["hotspots"])
        for sm in res["smells"]:
            all_smells.append({"filename": fname, **sm})

    all_hotspots.sort(key=lambda x: x["hotspot_score"], reverse=True)
    return {
        "file_count": len(mapping),
        "total_code_lines": total_code_lines,
        "total_functions": total_funcs,
        "total_classes": total_classes,
        "total_smells": len(all_smells),
        "files": per_file,
        "top_hotspots": all_hotspots[: max(1, int(top_n))],
        "smells": all_smells,
    }


def rank_hotspots(
    files: dict[str, str],
    top_n: int = 10,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Rank functions across files using weighted complexity hotspot scoring."""
    mapping = _normalize_files(files)
    merged = dict(_DEFAULT_WEIGHTS)
    if weights is not None:
        if not isinstance(weights, dict):
            raise ValueError("weights must be an object")
        for key in merged:
            if key in weights:
                merged[key] = float(weights[key])
    ranked: list[dict[str, Any]] = []
    for fname, src in mapping.items():
        res = analyze_source(src, filename=fname)
        for fn in res["functions"]:
            ranked.append({
                "filename": fname,
                "qualname": fn["qualname"],
                "lineno": fn["lineno"],
                "cyclomatic": fn["cyclomatic"],
                "cognitive": fn["cognitive"],
                "params": fn["params"],
                "lines": fn["lines"],
                "hotspot_score": _hotspot_score(fn, merged),
                "recommendations": fn["recommendations"],
            })
    ranked.sort(key=lambda x: x["hotspot_score"], reverse=True)
    return {"weights": merged, "total_functions": len(ranked), "hotspots": ranked[: max(1, int(top_n))]}


def check_cohesion(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Compute class cohesion report for a single Python source."""
    tree = _parse_module(source, filename)
    classes = _analyze_class_cohesion(tree, filename)
    flagged = [c["class_name"] for c in classes if c["low_cohesion_hint"]]
    return {"filename": filename, "class_count": len(classes), "low_cohesion_classes": flagged, "classes": classes}


def detect_code_smells(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Scan Python source for unused imports, dead branches, unreachable code, and structural smells."""
    analysis = analyze_source(source, filename=filename)
    by_kind: dict[str, int] = defaultdict(int)
    for item in analysis["smells"]:
        by_kind[item["kind"]] += 1
    return {
        "filename": filename,
        "total_smells": len(analysis["smells"]),
        "counts_by_kind": dict(by_kind),
        "smells": analysis["smells"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool invocation."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "analyze_source":
            result = analyze_source(
                payload["source"],
                filename=str(payload.get("filename", "<string>")),
                max_complexity=int(payload.get("max_complexity", 10)),
                max_nesting=int(payload.get("max_nesting", 4)),
            )
        elif name == "analyze_files":
            result = analyze_files(
                payload["files"],
                max_complexity=int(payload.get("max_complexity", 10)),
                max_nesting=int(payload.get("max_nesting", 4)),
                top_n=int(payload.get("top_n", 10)),
            )
        elif name == "rank_hotspots":
            result = rank_hotspots(
                payload["files"],
                top_n=int(payload.get("top_n", 10)),
                weights=payload.get("weights"),
            )
        elif name == "check_cohesion":
            result = check_cohesion(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "detect_code_smells":
            result = detect_code_smells(payload["source"], filename=str(payload.get("filename", "<string>")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline AST complexity lens")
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
