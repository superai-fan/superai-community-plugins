"""Pure-stdlib SI/IEC unit converter, dimensional analyzer, and uncertainty propagator."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-si-prefix-physics"

# Base dimension vector order: (M, L, T, I, Theta, N, J, Data)
_DIM_NAMES = ("M", "L", "T", "I", "Theta", "N", "J", "Data")

_BASE_UNITS: dict[str, tuple[float, tuple[int, ...]]] = {
    "g": (1e-3, (1, 0, 0, 0, 0, 0, 0, 0)),
    "kg": (1.0, (1, 0, 0, 0, 0, 0, 0, 0)),
    "t": (1000.0, (1, 0, 0, 0, 0, 0, 0, 0)),
    "m": (1.0, (0, 1, 0, 0, 0, 0, 0, 0)),
    "s": (1.0, (0, 0, 1, 0, 0, 0, 0, 0)),
    "min": (60.0, (0, 0, 1, 0, 0, 0, 0, 0)),
    "h": (3600.0, (0, 0, 1, 0, 0, 0, 0, 0)),
    "A": (1.0, (0, 0, 0, 1, 0, 0, 0, 0)),
    "K": (1.0, (0, 0, 0, 0, 1, 0, 0, 0)),
    "mol": (1.0, (0, 0, 0, 0, 0, 1, 0, 0)),
    "cd": (1.0, (0, 0, 0, 0, 0, 0, 1, 0)),
    "B": (1.0, (0, 0, 0, 0, 0, 0, 0, 1)),
    "bit": (0.125, (0, 0, 0, 0, 0, 0, 0, 1)),
    # Derived SI units
    "Hz": (1.0, (0, 0, -1, 0, 0, 0, 0, 0)),
    "N": (1.0, (1, 1, -2, 0, 0, 0, 0, 0)),
    "Pa": (1.0, (1, -1, -2, 0, 0, 0, 0, 0)),
    "bar": (1e5, (1, -1, -2, 0, 0, 0, 0, 0)),
    "J": (1.0, (1, 2, -2, 0, 0, 0, 0, 0)),
    "W": (1.0, (1, 2, -3, 0, 0, 0, 0, 0)),
    "C": (1.0, (0, 0, 1, 1, 0, 0, 0, 0)),
    "V": (1.0, (1, 2, -3, -1, 0, 0, 0, 0)),
    "Ohm": (1.0, (1, 2, -3, -2, 0, 0, 0, 0)),
    "F": (1.0, (-1, -2, 4, 2, 0, 0, 0, 0)),
    "L": (1e-3, (0, 3, 0, 0, 0, 0, 0, 0)),
}

_PREFIXES: dict[str, float] = {
    "Ki": 1024.0, "Mi": 1024.0 ** 2, "Gi": 1024.0 ** 3, "Ti": 1024.0 ** 4, "Pi": 1024.0 ** 5, "Ei": 1024.0 ** 6,
    "E": 1e18, "P": 1e15, "T": 1e12, "G": 1e9, "M": 1e6, "k": 1e3, "h": 1e2, "da": 1e1,
    "d": 1e-1, "c": 1e-2, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15,
    "": 1.0,
}

_ATOM_RE = re.compile(r"^([A-Za-z]+)(?:\^(-?\d+))?$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_unit",
        "description": "Parse a compound unit expression into SI base dimensions and scale factor.",
        "inputSchema": {
            "type": "object",
            "properties": {"unit": {"type": "string"}},
            "required": ["unit"],
        },
    },
    {
        "name": "check_dimensions",
        "description": "Check whether two compound unit expressions are dimensionally equivalent.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "left": {"type": "string"},
                "right": {"type": "string"},
            },
            "required": ["left", "right"],
        },
    },
    {
        "name": "convert_quantity",
        "description": "Convert a numeric quantity between compatible compound units.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "number"},
                "from_unit": {"type": "string"},
                "to_unit": {"type": "string"},
            },
            "required": ["value", "from_unit", "to_unit"],
        },
    },
    {
        "name": "convert_prefix",
        "description": "Convert numeric values between SI decimal and IEC binary prefixes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "number"},
                "from_prefix": {"type": "string"},
                "to_prefix": {"type": "string"},
            },
            "required": ["value", "from_prefix", "to_prefix"],
        },
    },
    {
        "name": "propagate_uncertainty",
        "description": "Propagate linear/RSS uncertainties for add, subtract, multiply, divide, or power.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operation": {"type": "string", "enum": ["add", "subtract", "multiply", "divide", "power"]},
                "a": {"type": "number"},
                "ua": {"type": "number"},
                "b": {"type": "number"},
                "ub": {"type": "number"},
                "exponent": {"type": "number"},
            },
            "required": ["operation", "a", "ua"],
        },
    },
]


def _resolve_single_unit(symbol: str) -> tuple[float, tuple[int, ...]]:
    sym = symbol.strip().replace("μ", "u")
    if sym in _BASE_UNITS:
        return _BASE_UNITS[sym]
    # Try longest prefix first (skip 'kg' splitting)
    for pfx in sorted(_PREFIXES.keys(), key=len, reverse=True):
        if not pfx or not sym.startswith(pfx):
            continue
        base = sym[len(pfx) :]
        if base == "kg":
            continue
        if base in _BASE_UNITS:
            b_scale, b_dim = _BASE_UNITS[base]
            return _PREFIXES[pfx] * b_scale, b_dim
    raise ValueError(f"Unknown unit symbol: {symbol!r}")


def _parse_compound_unit(expr: str) -> tuple[float, tuple[int, ...]]:
    if not isinstance(expr, str) or not expr.strip():
        raise ValueError("Unit expression must be a non-empty string")
    raw = expr.strip().replace("·", "*").replace(" ", "*")
    if raw in ("1", "dimensionless"):
        return 1.0, (0,) * len(_DIM_NAMES)

    scale = 1.0
    dims = [0] * len(_DIM_NAMES)
    tokens = re.split(r"([*/])", raw)
    sign = 1
    for tok in tokens:
        t = tok.strip()
        if not t:
            continue
        if t == "*":
            sign = 1
            continue
        if t == "/":
            sign = -1
            continue
        m = _ATOM_RE.match(t)
        if not m:
            raise ValueError(f"Invalid unit term {t!r} in {expr!r}")
        sym = m.group(1)
        exp = int(m.group(2)) if m.group(2) is not None else 1
        eff_exp = sign * exp
        u_scale, u_dim = _resolve_single_unit(sym)
        scale *= u_scale ** eff_exp
        for i in range(len(dims)):
            dims[i] += u_dim[i] * eff_exp
    return scale, tuple(dims)


def _format_dim_dict(dims: tuple[int, ...]) -> dict[str, int]:
    return {name: exp for name, exp in zip(_DIM_NAMES, dims) if exp != 0}


def _format_dim_str(dims: tuple[int, ...]) -> str:
    parts = [f"{name}^{exp}" if exp != 1 else name for name, exp in zip(_DIM_NAMES, dims) if exp != 0]
    return " * ".join(parts) if parts else "1"


def parse_unit(unit: str) -> dict[str, Any]:
    """Parse a compound unit expression into SI base dimensions and scale."""
    scale, dims = _parse_compound_unit(unit)
    return {
        "unit": unit,
        "si_scale": scale,
        "dimensions": _format_dim_dict(dims),
        "dimension_string": _format_dim_str(dims),
        "dimensionless": all(d == 0 for d in dims),
    }


def check_dimensions(left: str, right: str) -> dict[str, Any]:
    """Check whether two compound units share the exact same SI dimensions."""
    sl, dl = _parse_compound_unit(left)
    sr, dr = _parse_compound_unit(right)
    match = dl == dr
    return {
        "left": left,
        "right": right,
        "equivalent": match,
        "left_dimensions": _format_dim_str(dl),
        "right_dimensions": _format_dim_str(dr),
        "conversion_factor": (sl / sr) if match else None,
    }


def convert_quantity(value: float, from_unit: str, to_unit: str) -> dict[str, Any]:
    """Convert a quantity between two dimensionally compatible units."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("value must be numeric")
    sl, dl = _parse_compound_unit(from_unit)
    sr, dr = _parse_compound_unit(to_unit)
    if dl != dr:
        raise ValueError(
            f"Incompatible dimensions: {from_unit!r} [{_format_dim_str(dl)}] != {to_unit!r} [{_format_dim_str(dr)}]"
        )
    factor = sl / sr
    out_val = float(value) * factor
    return {
        "input_value": float(value),
        "from_unit": from_unit,
        "to_unit": to_unit,
        "factor": factor,
        "value": round(out_val, 10),
    }


def convert_prefix(value: float, from_prefix: str, to_prefix: str) -> dict[str, Any]:
    """Convert numeric values across SI decimal and IEC binary prefixes."""
    if from_prefix not in _PREFIXES or to_prefix not in _PREFIXES:
        raise ValueError(f"Unsupported prefix; allowed: {sorted(_PREFIXES.keys())}")
    factor = _PREFIXES[from_prefix] / _PREFIXES[to_prefix]
    result = float(value) * factor
    return {
        "input_value": float(value),
        "from_prefix": from_prefix,
        "to_prefix": to_prefix,
        "factor": factor,
        "value": round(result, 10),
    }


def propagate_uncertainty(
    operation: str,
    a: float,
    ua: float,
    b: float | None = None,
    ub: float | None = None,
    exponent: float | None = None,
) -> dict[str, Any]:
    """Propagate quadrature (RSS) and worst-case linear uncertainty bounds."""
    if ua < 0:
        raise ValueError("ua must be >= 0")
    fa, fua = float(a), float(ua)

    if operation == "power":
        if exponent is None:
            raise ValueError("power requires 'exponent'")
        n = float(exponent)
        val = fa ** n
        abs_rss = abs(n * (fa ** (n - 1.0)) * fua) if fa != 0 else 0.0
        abs_lin = abs_rss
    else:
        if b is None or ub is None or ub < 0:
            raise ValueError(f"{operation} requires numeric 'b' and 'ub >= 0'")
        fb, fub = float(b), float(ub)
        if operation == "add":
            val = fa + fb
            abs_rss = math.hypot(fua, fub)
            abs_lin = fua + fub
        elif operation == "subtract":
            val = fa - fb
            abs_rss = math.hypot(fua, fub)
            abs_lin = fua + fub
        elif operation == "multiply":
            val = fa * fb
            abs_rss = math.hypot(fb * fua, fa * fub)
            abs_lin = abs(fb) * fua + abs(fa) * fub
        elif operation == "divide":
            if fb == 0:
                raise ValueError("Division by zero")
            val = fa / fb
            abs_rss = math.hypot(fua / fb, (fa * fub) / (fb * fb))
            abs_lin = abs(fua / fb) + abs((fa * fub) / (fb * fb))
        else:
            raise ValueError(f"Unsupported operation: {operation!r}")

    rel_pct = (abs_rss / abs(val) * 100.0) if val != 0 else None
    return {
        "operation": operation,
        "value": round(val, 8),
        "uncertainty_rss": round(abs_rss, 8),
        "uncertainty_linear_max": round(abs_lin, 8),
        "relative_rss_percent": round(rel_pct, 4) if rel_pct is not None else None,
        "interval_rss": [round(val - abs_rss, 8), round(val + abs_rss, 8)],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_unit":
            res = parse_unit(unit=args["unit"])
        elif tool_name == "check_dimensions":
            res = check_dimensions(left=args["left"], right=args["right"])
        elif tool_name == "convert_quantity":
            res = convert_quantity(value=args["value"], from_unit=args["from_unit"], to_unit=args["to_unit"])
        elif tool_name == "convert_prefix":
            res = convert_prefix(value=args["value"], from_prefix=str(args["from_prefix"]), to_prefix=str(args["to_prefix"]))
        elif tool_name == "propagate_uncertainty":
            res = propagate_uncertainty(
                operation=str(args["operation"]),
                a=args["a"],
                ua=args["ua"],
                b=args.get("b"),
                ub=args.get("ub"),
                exponent=args.get("exponent"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SI/IEC unit & dimensional analyzer")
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
