"""Pure-Python stiff ODE implicit integrator (Backward Euler, Trapezoidal, Newton)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-ode-stiff-solver"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_stiff_linear",
        "description": "Integrate y' = A y + b using backward_euler, trapezoidal, or forward_euler.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "bias": {"type": "array"},
                "y0": {"type": "array"},
                "dt": {"type": "number", "default": 0.05},
                "steps": {"type": "integer", "default": 20},
                "method": {"type": "string", "enum": ["backward_euler", "trapezoidal", "forward_euler"], "default": "backward_euler"},
            },
            "required": ["matrix", "y0"],
        },
    },
    {
        "name": "solve_nonlinear_stiff",
        "description": "Integrate built-in stiff nonlinear presets using Backward Euler + Newton.",
        "input_schema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": ["logistic_stiff", "vanderpol", "decay_coupled"], "default": "vanderpol"},
                "y0": {"type": "array"},
                "mu": {"type": "number", "default": 10.0},
                "dt": {"type": "number", "default": 0.05},
                "steps": {"type": "integer", "default": 40},
            },
        },
    },
    {
        "name": "analyze_stability",
        "description": "Analyze Jacobian eigenvalues, stiffness ratio, and Forward-Euler dt limit.",
        "input_schema": {
            "type": "object",
            "properties": {
                "jacobian": {"type": "array"},
            },
            "required": ["jacobian"],
        },
    },
    {
        "name": "compare_methods",
        "description": "Compare Forward Euler, Backward Euler, and Trapezoidal on a stiff linear ODE.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "y0": {"type": "array"},
                "dt": {"type": "number", "default": 0.05},
                "steps": {"type": "integer", "default": 20},
            },
            "required": ["matrix", "y0"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_square(raw: Any, label: str = "matrix") -> list[list[float]]:
    if not isinstance(raw, list) or not raw or not all(isinstance(r, list) for r in raw):
        raise ValueError(f"{label} must be a non-empty square 2D numeric array")
    n = len(raw)
    mat: list[list[float]] = []
    for i, row in enumerate(raw):
        if len(row) != n:
            raise ValueError(f"{label}[{i}] must have length {n}")
        mat.append([float(v) for v in row])
    return mat


def _solve_linear(a: list[list[float]], rhs: list[float]) -> list[float]:
    n = len(rhs)
    aug = [a[i][:] + [rhs[i]] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[piv][col]) < 1e-14:
            raise ValueError("singular linear system during implicit step")
        if piv != col:
            aug[col], aug[piv] = aug[piv], aug[col]
        d = aug[col][col]
        for j in range(col, n + 1):
            aug[col][j] /= d
        for r in range(n):
            if r == col:
                continue
            f = aug[r][col]
            if f != 0.0:
                for j in range(col, n + 1):
                    aug[r][j] -= f * aug[col][j]
    return [aug[i][n] for i in range(n)]


def _matvec(a: Sequence[Sequence[float]], x: Sequence[float]) -> list[float]:
    return [sum(aij * xj for aij, xj in zip(row, x)) for row in a]


def _integrate_linear(
    mat: list[list[float]], bias: list[float], y0: list[float], dt: float, steps: int, method: str
) -> dict[str, Any]:
    n = len(y0)
    if method not in {"backward_euler", "trapezoidal", "forward_euler"}:
        raise ValueError("method must be backward_euler, trapezoidal, or forward_euler")
    eye = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    lhs_mat = None
    if method == "backward_euler":
        lhs_mat = [[eye[i][j] - dt * mat[i][j] for j in range(n)] for i in range(n)]
    elif method == "trapezoidal":
        lhs_mat = [[eye[i][j] - 0.5 * dt * mat[i][j] for j in range(n)] for i in range(n)]

    y = list(y0)
    blown_up = False
    sample_every = max(1, steps // 20)
    traj: list[dict[str, Any]] = [{"t": 0.0, "y": [round(v, 9) for v in y]}]

    for s in range(1, steps + 1):
        if method == "forward_euler":
            ay = _matvec(mat, y)
            y = [y[i] + dt * (ay[i] + bias[i]) for i in range(n)]
        elif method == "backward_euler":
            rhs = [y[i] + dt * bias[i] for i in range(n)]
            y = _solve_linear(lhs_mat, rhs)  # type: ignore[arg-type]
        else:
            ay = _matvec(mat, y)
            rhs = [y[i] + 0.5 * dt * (ay[i] + 2.0 * bias[i]) for i in range(n)]
            y = _solve_linear(lhs_mat, rhs)  # type: ignore[arg-type]

        if any(not math.isfinite(v) or abs(v) > 1e12 for v in y):
            blown_up = True
            break
        if s % sample_every == 0 or s == steps:
            traj.append({"t": round(s * dt, 9), "y": [round(v, 9) for v in y]})

    return {
        "method": method,
        "dt": dt,
        "steps_completed": steps if not blown_up else len(traj) - 1,
        "stable_bounded": not blown_up,
        "final_y": None if blown_up else [round(v, 9) for v in y],
        "final_norm": None if blown_up else round(math.sqrt(sum(v * v for v in y)), 9),
        "trajectory": traj,
    }


def _preset_f_and_jac(preset: str, y: list[float], mu: float) -> tuple[list[float], list[list[float]]]:
    if preset == "vanderpol":
        x, v = y
        f = [v, mu * (1.0 - x * x) * v - x]
        jac = [[0.0, 1.0], [-2.0 * mu * x * v - 1.0, mu * (1.0 - x * x)]]
        return f, jac
    if preset == "logistic_stiff":
        x = y[0]
        f = [mu * x * (1.0 - x)]
        jac = [[mu * (1.0 - 2.0 * x)]]
        return f, jac
    if preset == "decay_coupled":
        u, v = y
        f = [-mu * u + v, -v]
        jac = [[-mu, 1.0], [0.0, -1.0]]
        return f, jac
    raise ValueError("preset must be 'vanderpol', 'logistic_stiff', or 'decay_coupled'")


def _tool_solve_linear(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_square(args.get("matrix"))
    n = len(mat)
    y0_raw = args.get("y0")
    if not isinstance(y0_raw, list) or len(y0_raw) != n:
        raise ValueError(f"y0 must have length {n}")
    y0 = [float(v) for v in y0_raw]
    bias = [float(v) for v in args.get("bias", [0.0] * n)]
    if len(bias) != n:
        raise ValueError(f"bias must have length {n}")
    dt = float(args.get("dt", 0.05))
    steps = int(args.get("steps", 20))
    method = str(args.get("method", "backward_euler"))
    if dt <= 0 or steps < 1 or steps > 5000:
        raise ValueError("dt must be > 0 and steps in [1, 5000]")
    return _integrate_linear(mat, bias, y0, dt, steps, method)


def _tool_solve_nonlinear(args: dict[str, Any]) -> dict[str, Any]:
    preset = str(args.get("preset", "vanderpol"))
    mu = float(args.get("mu", 10.0))
    dt = float(args.get("dt", 0.05))
    steps = int(args.get("steps", 40))
    if dt <= 0 or steps < 1 or steps > 5000:
        raise ValueError("dt must be > 0 and steps in [1, 5000]")
    defaults = {"vanderpol": [2.0, 0.0], "logistic_stiff": [0.1], "decay_coupled": [1.0, 1.0]}
    if preset not in defaults:
        raise ValueError("unknown preset")
    y0_raw = args.get("y0", defaults[preset])
    y = [float(v) for v in y0_raw]
    n = len(y)
    if n != len(defaults[preset]):
        raise ValueError(f"preset '{preset}' expects y0 length {len(defaults[preset])}")

    total_newton = 0
    sample_every = max(1, steps // 20)
    traj = [{"t": 0.0, "y": [round(v, 9) for v in y]}]

    for s in range(1, steps + 1):
        y_next = list(y)
        for _ in range(15):
            f_val, jac = _preset_f_and_jac(preset, y_next, mu)
            res = [y_next[i] - y[i] - dt * f_val[i] for i in range(n)]
            if math.sqrt(sum(r * r for r in res)) < 1e-10:
                break
            g_mat = [[(1.0 if i == j else 0.0) - dt * jac[i][j] for j in range(n)] for i in range(n)]
            delta = _solve_linear(g_mat, [-r for r in res])
            y_next = [y_next[i] + delta[i] for i in range(n)]
            total_newton += 1
        y = y_next
        if s % sample_every == 0 or s == steps:
            traj.append({"t": round(s * dt, 9), "y": [round(v, 9) for v in y]})

    return {
        "preset": preset,
        "mu": mu,
        "dt": dt,
        "steps": steps,
        "total_newton_iterations": total_newton,
        "final_y": [round(v, 9) for v in y],
        "trajectory": traj,
    }


def _tool_analyze_stability(args: dict[str, Any]) -> dict[str, Any]:
    j_mat = _parse_square(args.get("jacobian"), "jacobian")
    n = len(j_mat)
    eigs_real: list[float] = []
    eigs_imag: list[float] = []
    if n == 1:
        eigs_real = [j_mat[0][0]]
        eigs_imag = [0.0]
    elif n == 2:
        tr = j_mat[0][0] + j_mat[1][1]
        det = j_mat[0][0] * j_mat[1][1] - j_mat[0][1] * j_mat[1][0]
        disc = tr * tr - 4.0 * det
        if disc >= 0:
            sq = math.sqrt(disc)
            eigs_real = [0.5 * (tr + sq), 0.5 * (tr - sq)]
            eigs_imag = [0.0, 0.0]
        else:
            sq = math.sqrt(-disc)
            eigs_real = [0.5 * tr, 0.5 * tr]
            eigs_imag = [0.5 * sq, -0.5 * sq]
    else:
        # Approximate via diagonal entries (exact for triangular/diagonal matrices)
        eigs_real = [j_mat[i][i] for i in range(n)]
        eigs_imag = [0.0] * n

    mags = [math.hypot(r, im) for r, im in zip(eigs_real, eigs_imag)]
    max_real = max(eigs_real)
    min_mag = min((m for m in mags if m > 1e-12), default=0.0)
    max_mag = max(mags) if mags else 0.0
    stiffness = (max_mag / min_mag) if min_mag > 0 else None
    is_stable = all(r < 0 for r in eigs_real)
    # Forward-Euler stability limit for real negative eigenvalues: dt <= -2 / lambda
    dt_limits = [-2.0 * r / (r * r + im * im) for r, im in zip(eigs_real, eigs_imag) if r < 0]
    fe_dt_max = min(dt_limits) if (is_stable and dt_limits) else None

    return {
        "dimension": n,
        "eigenvalues_real": [round(r, 9) for r in eigs_real],
        "eigenvalues_imag": [round(im, 9) for im in eigs_imag],
        "asymptotically_stable": is_stable,
        "stiffness_ratio": round(stiffness, 6) if stiffness is not None else None,
        "is_stiff": (stiffness is not None and stiffness >= 100.0),
        "forward_euler_dt_max": round(fe_dt_max, 9) if fe_dt_max is not None else None,
    }


def _tool_compare(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_square(args.get("matrix"))
    n = len(mat)
    y0 = [float(v) for v in args.get("y0", [])]
    if len(y0) != n:
        raise ValueError(f"y0 must have length {n}")
    dt = float(args.get("dt", 0.05))
    steps = int(args.get("steps", 20))
    bias = [0.0] * n
    out = {}
    for m in ("forward_euler", "backward_euler", "trapezoidal"):
        r = _integrate_linear(mat, bias, y0, dt, steps, m)
        out[m] = {
            "stable_bounded": r["stable_bounded"],
            "steps_completed": r["steps_completed"],
            "final_y": r["final_y"],
            "final_norm": r["final_norm"],
        }
    return {"dt": dt, "steps": steps, "comparison": out}


_DISPATCH = {
    "solve_stiff_linear": _tool_solve_linear,
    "solve_nonlinear_stiff": _tool_solve_nonlinear,
    "analyze_stability": _tool_analyze_stability,
    "compare_methods": _tool_compare,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return the standard SuperAI envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return _err(str(name), f"Unknown tool: {name}")
    if args is not None and not isinstance(args, dict):
        return _err(name, "args must be a JSON object")
    try:
        return _ok(name, handler(args or {}))
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="ode_stiff_solver")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps(_err(parsed.tool, f"Invalid JSON args: {exc}"), ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
