"""Pure-stdlib polynomial algebra, Horner evaluation, Durand-Kerner roots, and fitting."""

from __future__ import annotations

import argparse
import cmath
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-poly-roots-solver"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "poly_arithmetic",
        "description": "Perform add, subtract, multiply, divide, differentiate, or integrate on descending-order polynomials.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["add", "subtract", "multiply", "divide", "differentiate", "integrate"]},
                "a": {"type": "array", "items": {"type": "number"}},
                "b": {"type": "array", "items": {"type": "number"}},
                "constant": {"type": "number"},
            },
            "required": ["op", "a"],
        },
    },
    {
        "name": "poly_compute",
        "description": "Compute P(x) and P'(x) at x values using Horner's method.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "coeffs": {"type": "array", "items": {"type": "number"}},
                "xs": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["coeffs", "xs"],
        },
    },
    {
        "name": "find_roots",
        "description": "Find all real and complex roots of a polynomial using Durand-Kerner iteration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "coeffs": {"type": "array", "items": {"type": "number"}},
                "max_iter": {"type": "integer"},
                "tol": {"type": "number"},
            },
            "required": ["coeffs"],
        },
    },
    {
        "name": "lagrange_interpolate",
        "description": "Construct exact Lagrange interpolating polynomial through (x, y) points.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xs": {"type": "array", "items": {"type": "number"}},
                "ys": {"type": "array", "items": {"type": "number"}},
                "query_x": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["xs", "ys"],
        },
    },
    {
        "name": "poly_least_squares_fit",
        "description": "Fit a degree-d polynomial to (x, y) points via least squares.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xs": {"type": "array", "items": {"type": "number"}},
                "ys": {"type": "array", "items": {"type": "number"}},
                "degree": {"type": "integer"},
            },
            "required": ["xs", "ys", "degree"],
        },
    },
]


def _clean_coeffs(coeffs: Any) -> list[float]:
    if not isinstance(coeffs, list) or not coeffs:
        raise ValueError("coeffs must be a non-empty list of numbers (descending powers)")
    vals: list[float] = []
    for c in coeffs:
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(float(c)):
            raise ValueError(f"Invalid coefficient: {c!r}")
        vals.append(float(c))
    while len(vals) > 1 and abs(vals[0]) < 1e-14:
        vals.pop(0)
    return vals


def _round_poly(coeffs: list[float], digits: int = 8) -> list[float]:
    return [round(0.0 if abs(c) < 1e-12 else c, digits) for c in coeffs]


def _format_poly(coeffs: list[float]) -> str:
    deg = len(coeffs) - 1
    parts: list[str] = []
    for i, c in enumerate(coeffs):
        if abs(c) < 1e-12:
            continue
        p = deg - i
        mag = abs(c)
        sign = "-" if c < 0 else "+"
        coef_str = "" if (abs(mag - 1.0) < 1e-12 and p > 0) else f"{mag:g}"
        var_str = "" if p == 0 else ("x" if p == 1 else f"x^{p}")
        term = f"{coef_str}{var_str}"
        if not parts:
            parts.append(f"-{term}" if c < 0 else term)
        else:
            parts.append(f" {sign} {term}")
    return "".join(parts) if parts else "0"


def _poly_add(a: list[float], b: list[float], sign: float = 1.0) -> list[float]:
    n = max(len(a), len(b))
    pa = [0.0] * (n - len(a)) + a
    pb = [0.0] * (n - len(b)) + b
    return _clean_coeffs([x + sign * y for x, y in zip(pa, pb)])


def _poly_mul(a: list[float], b: list[float]) -> list[float]:
    out = [0.0] * (len(a) + len(b) - 1)
    for i, ca in enumerate(a):
        for j, cb in enumerate(b):
            out[i + j] += ca * cb
    return _clean_coeffs(out)


def _poly_div(a: list[float], b: list[float]) -> tuple[list[float], list[float]]:
    if len(b) == 1 and abs(b[0]) < 1e-14:
        raise ValueError("Division by zero polynomial")
    if len(a) < len(b):
        return [0.0], list(a)
    rem = list(a)
    lead = b[0]
    quot = [0.0] * (len(a) - len(b) + 1)
    for i in range(len(quot)):
        q = rem[i] / lead
        quot[i] = q
        for j, cb in enumerate(b):
            rem[i + j] -= q * cb
    return _clean_coeffs(quot), _clean_coeffs(rem)


def _horner_complex(coeffs: list[float], z: complex) -> tuple[complex, complex]:
    val = complex(coeffs[0], 0.0)
    deriv = 0.0 + 0.0j
    for c in coeffs[1:]:
        deriv = deriv * z + val
        val = val * z + c
    return val, deriv


def poly_arithmetic(
    op: str,
    a: list[float],
    b: list[float] | None = None,
    constant: float = 0.0,
) -> dict[str, Any]:
    """Perform basic polynomial algebra and calculus."""
    pa = _clean_coeffs(a)
    if op == "differentiate":
        if len(pa) == 1:
            res = [0.0]
        else:
            deg = len(pa) - 1
            res = _clean_coeffs([pa[i] * (deg - i) for i in range(deg)])
        return {"op": op, "coeffs": _round_poly(res), "formatted": _format_poly(_round_poly(res))}
    if op == "integrate":
        deg = len(pa) - 1
        res = [pa[i] / (deg - i + 1) for i in range(len(pa))] + [float(constant)]
        res = _clean_coeffs(res)
        return {"op": op, "coeffs": _round_poly(res), "formatted": _format_poly(_round_poly(res))}
    if b is None:
        raise ValueError(f"{op} requires polynomial 'b'")
    pb = _clean_coeffs(b)
    if op == "add":
        res = _poly_add(pa, pb, 1.0)
    elif op == "subtract":
        res = _poly_add(pa, pb, -1.0)
    elif op == "multiply":
        res = _poly_mul(pa, pb)
    elif op == "divide":
        q, r = _poly_div(pa, pb)
        return {
            "op": op,
            "quotient": _round_poly(q),
            "remainder": _round_poly(r),
            "quotient_formatted": _format_poly(_round_poly(q)),
            "remainder_formatted": _format_poly(_round_poly(r)),
        }
    else:
        raise ValueError(f"Unsupported op: {op!r}")
    return {"op": op, "coeffs": _round_poly(res), "formatted": _format_poly(_round_poly(res))}


def poly_compute(coeffs: list[float], xs: list[float]) -> dict[str, Any]:
    """Compute P(x) and P'(x) at each x via Horner's method."""
    p = _clean_coeffs(coeffs)
    if not isinstance(xs, list) or not xs:
        raise ValueError("xs must be a non-empty list of numbers")
    rows = []
    for x in xs:
        fx = float(x)
        val, deriv = _horner_complex(p, complex(fx, 0.0))
        rows.append({"x": fx, "value": round(val.real, 8), "derivative": round(deriv.real, 8)})
    return {"degree": len(p) - 1, "formatted": _format_poly(_round_poly(p)), "results": rows}


def find_roots(coeffs: list[float], max_iter: int = 500, tol: float = 1e-10) -> dict[str, Any]:
    """Find all real and complex roots of a polynomial."""
    p = _clean_coeffs(coeffs)
    deg = len(p) - 1
    if deg == 0:
        return {"degree": 0, "roots": [], "real_roots": [], "converged": True}

    monic = [c / p[0] for c in p]
    if deg == 1:
        roots = [complex(-monic[1], 0.0)]
        converged = True
    elif deg == 2:
        b, c = monic[1], monic[2]
        disc = cmath.sqrt(b * b - 4.0 * c)
        roots = [(-b + disc) / 2.0, (-b - disc) / 2.0]
        converged = True
    else:
        # Cauchy bound radius + asymmetric initial guesses
        radius = 1.0 + max(abs(c) for c in monic[1:])
        seed = cmath.exp(1j * 0.1234567)
        roots = [radius * (seed * cmath.exp(2j * math.pi * k / deg)) for k in range(deg)]
        converged = False
        for _ in range(max_iter):
            max_step = 0.0
            for i in range(deg):
                val, _ = _horner_complex(monic, roots[i])
                denom = 1.0 + 0.0j
                for j in range(deg):
                    if i != j:
                        diff = roots[i] - roots[j]
                        denom *= diff if abs(diff) > 1e-15 else 1e-15
                delta = val / denom
                roots[i] -= delta
                max_step = max(max_step, abs(delta))
            if max_step < tol:
                converged = True
                break

    formatted_roots: list[dict[str, Any]] = []
    real_roots: list[float] = []
    for r in roots:
        val, _ = _horner_complex(p, r)
        is_real = abs(r.imag) < 1e-6
        re_val = round(0.0 if abs(r.real) < 1e-10 else r.real, 8)
        im_val = round(0.0 if is_real else r.imag, 8)
        if is_real:
            real_roots.append(re_val)
        formatted_roots.append({
            "real": re_val,
            "imag": im_val,
            "is_real": is_real,
            "residual": round(abs(val), 10),
        })
    real_roots.sort()
    formatted_roots.sort(key=lambda d: (0 if d["is_real"] else 1, d["real"], d["imag"]))
    return {"degree": deg, "converged": converged, "real_roots": real_roots, "roots": formatted_roots}


def lagrange_interpolate(xs: list[float], ys: list[float], query_x: list[float] | None = None) -> dict[str, Any]:
    """Compute exact Lagrange interpolating polynomial through (xs, ys)."""
    if not isinstance(xs, list) or not isinstance(ys, list) or len(xs) != len(ys) or not xs:
        raise ValueError("xs and ys must be non-empty lists of equal length")
    fxs = [float(x) for x in xs]
    fys = [float(y) for y in ys]
    if len(set(fxs)) != len(fxs):
        raise ValueError("xs values must be distinct")

    total = [0.0]
    for i in range(len(fxs)):
        basis = [1.0]
        denom = 1.0
        for j in range(len(fxs)):
            if i != j:
                basis = _poly_mul(basis, [1.0, -fxs[j]])
                denom *= (fxs[i] - fxs[j])
        scaled = [c * (fys[i] / denom) for c in basis]
        total = _poly_add(total, scaled, 1.0)

    out: dict[str, Any] = {
        "degree": len(total) - 1,
        "coeffs": _round_poly(total),
        "formatted": _format_poly(_round_poly(total)),
    }
    if query_x:
        out["predictions"] = [
            {"x": float(q), "y": round(_horner_complex(total, complex(float(q), 0.0))[0].real, 8)}
            for q in query_x
        ]
    return out


def _solve_linear(mat: list[list[float]], rhs: list[float]) -> list[float]:
    n = len(rhs)
    aug = [mat[i][:] + [rhs[i]] for i in range(n)]
    for k in range(n):
        piv = max(range(k, n), key=lambda i: abs(aug[i][k]))
        if abs(aug[piv][k]) < 1e-14:
            raise ValueError("Singular normal-equation matrix")
        aug[k], aug[piv] = aug[piv], aug[k]
        diag = aug[k][k]
        for j in range(k, n + 1):
            aug[k][j] /= diag
        for i in range(n):
            if i != k:
                fac = aug[i][k]
                for j in range(k, n + 1):
                    aug[i][j] -= fac * aug[k][j]
    return [aug[i][n] for i in range(n)]


def poly_least_squares_fit(xs: list[float], ys: list[float], degree: int) -> dict[str, Any]:
    """Fit a degree-d polynomial using least-squares normal equations."""
    if not isinstance(xs, list) or not isinstance(ys, list) or len(xs) != len(ys) or not xs:
        raise ValueError("xs and ys must be non-empty lists of equal length")
    if degree < 0 or degree >= len(xs):
        raise ValueError("Require 0 <= degree < len(xs)")
    fxs = [float(x) for x in xs]
    fys = [float(y) for y in ys]
    m = degree + 1
    # Ascending order internally for normal equations, then reverse
    ata = [[sum(x ** (i + j) for x in fxs) for j in range(m)] for i in range(m)]
    aty = [sum((x ** i) * y for x, y in zip(fxs, fys)) for i in range(m)]
    asc = _solve_linear(ata, aty)
    coeffs = _clean_coeffs(list(reversed(asc)))

    preds = [_horner_complex(coeffs, complex(x, 0.0))[0].real for x in fxs]
    mean_y = sum(fys) / len(fys)
    ss_res = sum((y - p) ** 2 for y, p in zip(fys, preds))
    ss_tot = sum((y - mean_y) ** 2 for y in fys)
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0
    rmse = math.sqrt(ss_res / len(fys))
    return {
        "degree": degree,
        "coeffs": _round_poly(coeffs),
        "formatted": _format_poly(_round_poly(coeffs)),
        "r_squared": round(max(0.0, r2), 8),
        "rmse": round(rmse, 8),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "poly_arithmetic":
            res = poly_arithmetic(op=str(args["op"]), a=args["a"], b=args.get("b"), constant=float(args.get("constant", 0.0)))
        elif tool_name == "poly_compute":
            res = poly_compute(coeffs=args["coeffs"], xs=args["xs"])
        elif tool_name == "find_roots":
            res = find_roots(coeffs=args["coeffs"], max_iter=int(args.get("max_iter", 500)), tol=float(args.get("tol", 1e-10)))
        elif tool_name == "lagrange_interpolate":
            res = lagrange_interpolate(xs=args["xs"], ys=args["ys"], query_x=args.get("query_x"))
        elif tool_name == "poly_least_squares_fit":
            res = poly_least_squares_fit(xs=args["xs"], ys=args["ys"], degree=int(args["degree"]))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Polynomial algebra & roots solver")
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
