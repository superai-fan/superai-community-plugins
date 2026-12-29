"""Safe AST math calculator, physical unit converter, and offline FX currency calculator."""

from __future__ import annotations

import argparse
import ast
import json
import math
import operator
import sys
from typing import Any, Callable

PLUGIN_ID = "superai-unit-fx-calculator"
MAX_AST_NODES = 128
MAX_EXPONENT = 1000
MAX_FACTORIAL = 170

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calc_math",
        "description": "Safely compute a math expression via AST walking with no dynamic code execution.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "Arithmetic expression, e.g. 'sqrt(144) + 2**5'."},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "convert_unit",
        "description": "Convert physical values across length, mass, temperature, storage, and time units.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "number", "description": "Numeric value to convert."},
                "from_unit": {"type": "string", "description": "Source unit symbol (e.g. km, lb, C, GiB, h)."},
                "to_unit": {"type": "string", "description": "Target unit symbol (e.g. mi, kg, F, MB, min)."},
            },
            "required": ["value", "from_unit", "to_unit"],
        },
    },
    {
        "name": "convert_currency",
        "description": "Convert currency amounts using offline static reference rates or custom overrides.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "amount": {"type": "number", "description": "Monetary amount to convert."},
                "from_currency": {"type": "string", "description": "ISO currency code (e.g. USD, CNY, EUR)."},
                "to_currency": {"type": "string", "description": "ISO target currency code."},
                "custom_rates": {
                    "type": "object",
                    "description": "Optional mapping of currency code -> units per 1 USD.",
                },
            },
            "required": ["amount", "from_currency", "to_currency"],
        },
    },
]

_BIN_OPS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}

_UNARY_OPS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
}


def _safe_factorial(x: float) -> int:
    if not float(x).is_integer() or x < 0:
        raise ValueError("factorial requires a non-negative integer.")
    n = int(x)
    if n > MAX_FACTORIAL:
        raise ValueError(f"factorial input exceeds limit ({MAX_FACTORIAL}).")
    return math.factorial(n)


_FUNCTIONS: dict[str, Callable[..., Any]] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "floor": math.floor,
    "ceil": math.ceil,
    "factorial": _safe_factorial,
}

# Linear unit tables mapped to (category, factor_to_base)
_LINEAR_UNITS: dict[str, tuple[str, float]] = {
    # length -> meter
    "nm": ("length", 1e-9),
    "um": ("length", 1e-6),
    "mm": ("length", 1e-3),
    "cm": ("length", 1e-2),
    "m": ("length", 1.0),
    "km": ("length", 1000.0),
    "in": ("length", 0.0254),
    "ft": ("length", 0.3048),
    "yd": ("length", 0.9144),
    "mi": ("length", 1609.344),
    # mass -> kilogram
    "mg": ("mass", 1e-6),
    "g": ("mass", 1e-3),
    "kg": ("mass", 1.0),
    "t": ("mass", 1000.0),
    "oz": ("mass", 0.028349523125),
    "lb": ("mass", 0.45359237),
    # storage -> byte
    "b": ("storage", 1.0),
    "kb": ("storage", 1000.0),
    "mb": ("storage", 1000.0**2),
    "gb": ("storage", 1000.0**3),
    "tb": ("storage", 1000.0**4),
    "kib": ("storage", 1024.0),
    "mib": ("storage", 1024.0**2),
    "gib": ("storage", 1024.0**3),
    "tib": ("storage", 1024.0**4),
    # time -> second
    "ms": ("time", 1e-3),
    "s": ("time", 1.0),
    "sec": ("time", 1.0),
    "min": ("time", 60.0),
    "h": ("time", 3600.0),
    "hr": ("time", 3600.0),
    "d": ("time", 86400.0),
    "wk": ("time", 604800.0),
}

_TEMP_UNITS = {"c", "f", "k"}

# Offline static indicative FX rates relative to 1.0 USD
_REFERENCE_RATES_PER_USD: dict[str, float] = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "CNY": 7.20,
    "JPY": 152.0,
    "HKD": 7.78,
    "TWD": 32.1,
    "SGD": 1.34,
    "KRW": 1370.0,
    "CAD": 1.37,
    "AUD": 1.52,
    "CHF": 0.88,
    "INR": 84.0,
}


def _compute_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError(f"Disallowed constant type: {type(node.value).__name__}")
        return node.value
    if isinstance(node, ast.Name):
        key = node.id.lower()
        if key in _CONSTANTS:
            return _CONSTANTS[key]
        raise ValueError(f"Unknown identifier: {node.id!r}")
    if isinstance(node, ast.UnaryOp):
        op_fn = _UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        return op_fn(_compute_node(node.operand))
    if isinstance(node, ast.BinOp):
        left = _compute_node(node.left)
        right = _compute_node(node.right)
        if isinstance(node.op, ast.Pow):
            if abs(right) > MAX_EXPONENT:
                raise ValueError(f"Exponent exceeds safety limit ({MAX_EXPONENT}).")
            return left**right
        op_fn = _BIN_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")
        return op_fn(left, right)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.keywords:
            raise ValueError("Only simple allowlisted math function calls are permitted.")
        fn = _FUNCTIONS.get(node.func.id)
        if fn is None:
            raise ValueError(f"Function not allowed: {node.func.id!r}")
        args = [_compute_node(arg) for arg in node.args]
        return fn(*args)
    raise ValueError(f"Disallowed syntax element: {type(node).__name__}")


def calc_math(expression: str) -> dict[str, Any]:
    """Parse and compute a math expression safely using Python's ast module."""
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("'expression' must be a non-empty string.")
    if len(expression) > 256:
        raise ValueError("Expression exceeds maximum length (256).")
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Invalid math syntax: {exc.msg}") from exc
    node_count = sum(1 for _ in ast.walk(tree))
    if node_count > MAX_AST_NODES:
        raise ValueError(f"Expression complexity exceeds limit ({MAX_AST_NODES} nodes).")
    result = _compute_node(tree.body)
    if isinstance(result, float) and not math.isfinite(result):
        raise ValueError("Result is not finite.")
    return {"expression": expression.strip(), "value": result, "ast_nodes": node_count}


def _convert_temperature(value: float, src: str, dst: str) -> float:
    if src == "c":
        kelvin = value + 273.15
    elif src == "f":
        kelvin = (value - 32.0) * 5.0 / 9.0 + 273.15
    else:
        kelvin = value
    if dst == "c":
        return kelvin - 273.15
    if dst == "f":
        return (kelvin - 273.15) * 9.0 / 5.0 + 32.0
    return kelvin


def convert_unit(value: float, from_unit: str, to_unit: str) -> dict[str, Any]:
    """Convert a numeric value between compatible physical units."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("'value' must be numeric.")
    src = from_unit.strip().lower()
    dst = to_unit.strip().lower()
    if src in _TEMP_UNITS and dst in _TEMP_UNITS:
        converted = _convert_temperature(float(value), src, dst)
        return {
            "category": "temperature",
            "input": {"value": value, "unit": src.upper()},
            "value": round(converted, 6),
            "unit": dst.upper(),
        }
    if src not in _LINEAR_UNITS or dst not in _LINEAR_UNITS:
        raise ValueError(f"Unsupported unit pair: {from_unit!r} -> {to_unit!r}")
    src_cat, src_factor = _LINEAR_UNITS[src]
    dst_cat, dst_factor = _LINEAR_UNITS[dst]
    if src_cat != dst_cat:
        raise ValueError(f"Incompatible unit categories: {src_cat} vs {dst_cat}")
    converted = (float(value) * src_factor) / dst_factor
    return {
        "category": src_cat,
        "input": {"value": value, "unit": src},
        "value": round(converted, 10),
        "unit": dst,
    }


def convert_currency(
    amount: float,
    from_currency: str,
    to_currency: str,
    custom_rates: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Convert monetary amounts using offline reference FX rates or caller overrides."""
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise ValueError("'amount' must be numeric.")
    rates = dict(_REFERENCE_RATES_PER_USD)
    source_label = "offline_static_reference"
    if custom_rates:
        for code, rate in custom_rates.items():
            if not isinstance(rate, (int, float)) or isinstance(rate, bool) or rate <= 0:
                raise ValueError(f"Invalid custom rate for {code!r}: must be > 0.")
            rates[code.strip().upper()] = float(rate)
        source_label = "offline_reference_with_custom_overrides"
    src = from_currency.strip().upper()
    dst = to_currency.strip().upper()
    if src not in rates or dst not in rates:
        raise ValueError(f"Unsupported currency code(s): {src}, {dst}. Available: {', '.join(sorted(rates))}")
    usd_value = float(amount) / rates[src]
    converted = usd_value * rates[dst]
    effective_rate = rates[dst] / rates[src]
    return {
        "from_currency": src,
        "to_currency": dst,
        "amount": amount,
        "value": round(converted, 4),
        "rate": round(effective_rate, 6),
        "rate_source": source_label,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Dispatch MCP tool invocation."""
    try:
        if tool_name == "calc_math":
            return {"ok": True, "result": calc_math(str(arguments.get("expression", "")))}
        if tool_name == "convert_unit":
            return {
                "ok": True,
                "result": convert_unit(
                    value=arguments["value"],
                    from_unit=str(arguments.get("from_unit", "")),
                    to_unit=str(arguments.get("to_unit", "")),
                ),
            }
        if tool_name == "convert_currency":
            return {
                "ok": True,
                "result": convert_currency(
                    amount=arguments["amount"],
                    from_currency=str(arguments.get("from_currency", "")),
                    to_currency=str(arguments.get("to_currency", "")),
                    custom_rates=arguments.get("custom_rates"),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Unit & FX Calculator CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(args.args)
        if not isinstance(payload, dict):
            raise ValueError("--args must be a JSON object.")
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    response = handle_tool(args.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
