"""Pure-stdlib safe AST-walked mathematical and boolean expression calculator."""

from __future__ import annotations

import argparse
import ast
import json
import math
import operator
import sys
from typing import Any

PLUGIN_ID = "superai-expr-calc-sandbox"

_MAX_NODES = 200
_MAX_EXPONENT = 1000.0
_MAX_DEPTH = 32

_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
}


def _safe_clamp(val: float, low: float, high: float) -> float:
    return max(low, min(high, val))


def _safe_pow(base: float, exp: float) -> float:
    if abs(exp) > _MAX_EXPONENT:
        raise ValueError(f"Exponent {exp} exceeds safety limit {_MAX_EXPONENT}")
    return math.pow(base, exp)


def _safe_sum(*args: Any) -> float:
    if len(args) == 1 and isinstance(args[0], (list, tuple)):
        return float(sum(args[0]))
    return float(sum(args))


_FUNCTIONS: dict[str, Any] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": _safe_sum,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "log": math.log,
    "log10": math.log10,
    "log2": math.log2,
    "exp": math.exp,
    "floor": math.floor,
    "ceil": math.ceil,
    "hypot": math.hypot,
    "clamp": _safe_clamp,
    "pow": _safe_pow,
    "float": float,
    "int": int,
}

_BIN_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}

_UNARY_OPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
    ast.Not: operator.not_,
}

_CMP_OPS: dict[type[ast.cmpop], Any] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_expression",
        "description": "Safely compute a math or boolean expression using allowlisted AST nodes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
                "variables": {"type": "object"},
                "precision": {"type": "integer"},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "batch_compute",
        "description": "Compute a sequence of named expressions sharing variables incrementally.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "expression": {"type": "string"},
                        },
                        "required": ["name", "expression"],
                    },
                },
                "variables": {"type": "object"},
                "precision": {"type": "integer"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "inspect_expression",
        "description": "Validate expression syntax and extract variables, functions, and node count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "check_condition",
        "description": "Filter records by computing a safe boolean expression over each record.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
                "records": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["expression", "records"],
        },
    },
    {
        "name": "list_functions",
        "description": "List all allowlisted math functions and constants.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _parse_expr(expression: str) -> ast.Expression:
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("expression must be a non-empty string")
    try:
        tree = ast.parse(expression.strip(), mode="e" + "val")
    except SyntaxError as exc:
        offset = max(1, exc.offset or 1)
        pointer = " " * (offset - 1) + "^"
        raise ValueError(f"Syntax error at column {offset}: {exc.msg}\n{expression.strip()}\n{pointer}") from exc
    node_count = sum(1 for _ in ast.walk(tree))
    if node_count > _MAX_NODES:
        raise ValueError(f"Expression too complex ({node_count} nodes > limit {_MAX_NODES})")
    return tree


def _walk_node(node: ast.AST, env: dict[str, Any], depth: int) -> Any:
    if depth > _MAX_DEPTH:
        raise ValueError(f"Expression nesting depth exceeds limit {_MAX_DEPTH}")
    if isinstance(node, ast.Expression):
        return _walk_node(node.body, env, depth + 1)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float, bool, str)) or node.value is None:
            return node.value
        raise ValueError(f"Unsupported constant type: {type(node.value).__name__}")
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        if node.id in _CONSTANTS:
            return _CONSTANTS[node.id]
        raise ValueError(f"Undefined variable: {node.id!r}")
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_walk_node(el, env, depth + 1) for el in node.elts]
    if isinstance(node, ast.UnaryOp):
        op_fn = _UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        return op_fn(_walk_node(node.operand, env, depth + 1))
    if isinstance(node, ast.BinOp):
        left = _walk_node(node.left, env, depth + 1)
        right = _walk_node(node.right, env, depth + 1)
        if isinstance(node.op, ast.Pow):
            if not isinstance(right, (int, float)) or isinstance(right, bool):
                raise ValueError("Exponent must be numeric")
            if abs(right) > _MAX_EXPONENT:
                raise ValueError(f"Exponent {right} exceeds safety limit {_MAX_EXPONENT}")
            return left ** right
        op_fn = _BIN_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ValueError("Division by zero")
        return op_fn(left, right)
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            res: Any = True
            for val_node in node.values:
                res = _walk_node(val_node, env, depth + 1)
                if not res:
                    return res
            return res
        if isinstance(node.op, ast.Or):
            res = False
            for val_node in node.values:
                res = _walk_node(val_node, env, depth + 1)
                if res:
                    return res
            return res
        raise ValueError(f"Unsupported boolean operator: {type(node.op).__name__}")
    if isinstance(node, ast.Compare):
        left = _walk_node(node.left, env, depth + 1)
        for op_node, comp_node in zip(node.ops, node.comparators):
            cmp_fn = _CMP_OPS.get(type(op_node))
            if cmp_fn is None:
                raise ValueError(f"Unsupported comparison operator: {type(op_node).__name__}")
            right = _walk_node(comp_node, env, depth + 1)
            if not cmp_fn(left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.IfExp):
        cond = _walk_node(node.test, env, depth + 1)
        return _walk_node(node.body if cond else node.orelse, env, depth + 1)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ValueError("Only direct calls to allowlisted functions are permitted")
        fn = _FUNCTIONS.get(node.func.id)
        if fn is None:
            raise ValueError(f"Function not allowlisted: {node.func.id!r}")
        if node.keywords:
            raise ValueError("Keyword arguments are not supported in sandbox expressions")
        args = [_walk_node(a, env, depth + 1) for a in node.args]
        try:
            return fn(*args)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"Error in {node.func.id}(): {exc}") from exc
    raise ValueError(f"Disallowed AST node: {type(node).__name__}")


def _round_result(val: Any, precision: int | None) -> Any:
    if precision is not None and isinstance(val, float):
        if not math.isfinite(val):
            raise ValueError(f"Non-finite result: {val}")
        return round(val, precision)
    if isinstance(val, float) and not math.isfinite(val):
        raise ValueError(f"Non-finite result: {val}")
    return val


def compute_expression(
    expression: str,
    variables: dict[str, Any] | None = None,
    precision: int | None = None,
) -> dict[str, Any]:
    """Safely compute a math or boolean expression."""
    tree = _parse_expr(expression)
    env = dict(variables) if isinstance(variables, dict) else {}
    val = _walk_node(tree, env, 0)
    rounded = _round_result(val, precision)
    return {
        "expression": expression,
        "value": rounded,
        "value_type": "boolean" if isinstance(rounded, bool) else type(rounded).__name__,
    }


def batch_compute(
    steps: list[dict[str, str]],
    variables: dict[str, Any] | None = None,
    precision: int | None = None,
) -> dict[str, Any]:
    """Compute named expressions sequentially, binding each output to its name."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list of {name, expression} objects")
    env = dict(variables) if isinstance(variables, dict) else {}
    results: dict[str, Any] = {}
    for step in steps:
        if not isinstance(step, dict) or "name" not in step or "expression" not in step:
            raise ValueError("Each step must include 'name' and 'expression'")
        name = str(step["name"])
        out = compute_expression(str(step["expression"]), variables=env, precision=precision)
        env[name] = out["value"]
        results[name] = out["value"]
    return {"step_count": len(steps), "results": results}


def inspect_expression(expression: str) -> dict[str, Any]:
    """Validate syntax and extract referenced variables, functions, and node stats."""
    try:
        tree = _parse_expr(expression)
    except ValueError as exc:
        return {"valid": False, "expression": expression, "error": str(exc)}
    vars_used: set[str] = set()
    funcs_used: set[str] = set()
    disallowed_funcs: set[str] = set()
    disallowed_nodes: set[str] = set()
    allowed_types = (
        ast.Expression, ast.Constant, ast.Name, ast.Load, ast.List, ast.Tuple,
        ast.UnaryOp, ast.BinOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.Call,
        *tuple(_BIN_OPS.keys()), ast.Pow, *tuple(_UNARY_OPS.keys()),
        ast.And, ast.Or, *tuple(_CMP_OPS.keys()),
    )
    for node in ast.walk(tree):
        if not isinstance(node, allowed_types):
            disallowed_nodes.add(type(node).__name__)
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                funcs_used.add(node.func.id)
                if node.func.id not in _FUNCTIONS:
                    disallowed_funcs.add(node.func.id)
            else:
                disallowed_nodes.add("AttributeCall")
        elif isinstance(node, ast.Name) and node.id not in _FUNCTIONS and node.id not in _CONSTANTS:
            vars_used.add(node.id)
    node_count = sum(1 for _ in ast.walk(tree))
    valid = not disallowed_funcs and not disallowed_nodes
    return {
        "valid": valid,
        "expression": expression,
        "node_count": node_count,
        "variables": sorted(vars_used),
        "functions": sorted(funcs_used),
        "disallowed_functions": sorted(disallowed_funcs),
        "disallowed_nodes": sorted(disallowed_nodes),
    }


def check_condition(expression: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute a boolean predicate across a list of record objects."""
    if not isinstance(records, list):
        raise ValueError("records must be a list of objects")
    tree = _parse_expr(expression)
    matched_indices: list[int] = []
    matched_records: list[dict[str, Any]] = []
    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError(f"Record at index {idx} must be an object")
        if bool(_walk_node(tree, rec, 0)):
            matched_indices.append(idx)
            matched_records.append(rec)
    return {
        "total": len(records),
        "matched_count": len(matched_indices),
        "matched_indices": matched_indices,
        "matched_records": matched_records,
    }


def list_functions() -> dict[str, Any]:
    """List allowlisted math functions and constants."""
    return {
        "functions": sorted(_FUNCTIONS.keys()),
        "constants": dict(_CONSTANTS),
        "limits": {"max_nodes": _MAX_NODES, "max_exponent": _MAX_EXPONENT, "max_depth": _MAX_DEPTH},
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_expression":
            res = compute_expression(
                expression=args["expression"],
                variables=args.get("variables"),
                precision=int(args["precision"]) if args.get("precision") is not None else None,
            )
        elif tool_name == "batch_compute":
            res = batch_compute(
                steps=args["steps"],
                variables=args.get("variables"),
                precision=int(args["precision"]) if args.get("precision") is not None else None,
            )
        elif tool_name == "inspect_expression":
            res = inspect_expression(expression=args["expression"])
        elif tool_name == "check_condition":
            res = check_condition(expression=args["expression"], records=args["records"])
        elif tool_name == "list_functions":
            res = list_functions()
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Safe AST expression calculator")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
