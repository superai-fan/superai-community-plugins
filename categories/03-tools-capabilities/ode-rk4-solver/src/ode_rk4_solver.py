"""Pure-stdlib numerical ODE integrator: Euler, Midpoint, and RK4."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Callable

PLUGIN_ID = "superai-ode-rk4-solver"

_SYSTEM_META: dict[str, dict[str, Any]] = {
    "exponential": {
        "vars": ["y"],
        "defaults": {"k": -0.5},
        "description": "dy/dt = k * y",
        "invariant": "none",
    },
    "logistic": {
        "vars": ["P"],
        "defaults": {"r": 0.8, "K": 100.0},
        "description": "dP/dt = r * P * (1 - P / K)",
        "invariant": "none",
    },
    "harmonic": {
        "vars": ["x", "v"],
        "defaults": {"omega": 1.0},
        "description": "dx/dt = v, dv/dt = -omega^2 * x",
        "invariant": "energy = 0.5 * (v^2 + omega^2 * x^2)",
    },
    "damped_oscillator": {
        "vars": ["x", "v"],
        "defaults": {"omega": 1.0, "zeta": 0.15},
        "description": "dx/dt = v, dv/dt = -2*zeta*omega*v - omega^2*x",
        "invariant": "none",
    },
    "lotka_volterra": {
        "vars": ["prey", "pred"],
        "defaults": {"alpha": 1.0, "beta": 0.1, "gamma": 1.5, "delta": 0.075},
        "description": "Predator-prey coupled nonlinear dynamics",
        "invariant": "H = delta*x - gamma*ln(x) + beta*y - alpha*ln(y)",
    },
    "sir": {
        "vars": ["S", "I", "R"],
        "defaults": {"beta": 0.3, "gamma": 0.1},
        "description": "SIR epidemic compartment model",
        "invariant": "N = S + I + R",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "integrate_system",
        "description": "Integrate a built-in ODE system using euler, midpoint, or rk4.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "system": {"type": "string", "enum": list(_SYSTEM_META.keys())},
                "y0": {"type": "array", "items": {"type": "number"}},
                "params": {"type": "object"},
                "t0": {"type": "number"},
                "t_end": {"type": "number"},
                "dt": {"type": "number"},
                "method": {"type": "string", "enum": ["euler", "midpoint", "rk4"]},
                "sample_every": {"type": "integer"},
                "output_format": {"type": "string", "enum": ["json", "csv"]},
            },
            "required": ["system", "y0", "t_end"],
        },
    },
    {
        "name": "integrate_linear_ode",
        "description": "Integrate a coupled linear ODE system dy/dt = A*y + b.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "a_matrix": {"type": "array"},
                "b_vector": {"type": "array"},
                "y0": {"type": "array", "items": {"type": "number"}},
                "t_end": {"type": "number"},
                "dt": {"type": "number"},
                "method": {"type": "string", "enum": ["euler", "midpoint", "rk4"]},
                "sample_every": {"type": "integer"},
            },
            "required": ["a_matrix", "y0", "t_end"],
        },
    },
    {
        "name": "compare_integrators",
        "description": "Compare euler, midpoint, and rk4 final states and conservation drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "system": {"type": "string", "enum": list(_SYSTEM_META.keys())},
                "y0": {"type": "array", "items": {"type": "number"}},
                "params": {"type": "object"},
                "t_end": {"type": "number"},
                "dt": {"type": "number"},
            },
            "required": ["system", "y0", "t_end", "dt"],
        },
    },
    {
        "name": "detect_equilibrium",
        "description": "Analyze an ODE trajectory for steady-state convergence, extrema, and oscillation peaks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trajectory": {"type": "array", "items": {"type": "object"}},
                "var_index": {"type": "integer"},
                "tol": {"type": "number"},
            },
            "required": ["trajectory"],
        },
    },
    {
        "name": "list_systems",
        "description": "List built-in ODE systems, parameters, and conservation invariants.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _make_rhs(system: str, params: dict[str, float]) -> Callable[[float, list[float]], list[float]]:
    if system == "exponential":
        k = params["k"]
        return lambda t, y: [k * y[0]]
    if system == "logistic":
        r, cap = params["r"], params["K"]
        return lambda t, y: [r * y[0] * (1.0 - y[0] / cap)]
    if system == "harmonic":
        w2 = params["omega"] ** 2
        return lambda t, y: [y[1], -w2 * y[0]]
    if system == "damped_oscillator":
        w = params["omega"]
        z = params["zeta"]
        return lambda t, y: [y[1], -2.0 * z * w * y[1] - (w ** 2) * y[0]]
    if system == "lotka_volterra":
        a, b, g, d = params["alpha"], params["beta"], params["gamma"], params["delta"]
        return lambda t, y: [a * y[0] - b * y[0] * y[1], d * y[0] * y[1] - g * y[1]]
    if system == "sir":
        beta, gamma = params["beta"], params["gamma"]
        return lambda t, y: [
            -beta * y[0] * y[1] / max(1e-12, y[0] + y[1] + y[2]),
            beta * y[0] * y[1] / max(1e-12, y[0] + y[1] + y[2]) - gamma * y[1],
            gamma * y[1],
        ]
    raise ValueError(f"Unknown system: {system!r}")


def _invariant_value(system: str, y: list[float], params: dict[str, float]) -> float | None:
    if system == "harmonic":
        return 0.5 * (y[1] ** 2 + (params["omega"] ** 2) * (y[0] ** 2))
    if system == "sir":
        return y[0] + y[1] + y[2]
    if system == "lotka_volterra" and y[0] > 0 and y[1] > 0:
        return params["delta"] * y[0] - params["gamma"] * math.log(y[0]) + params["beta"] * y[1] - params["alpha"] * math.log(y[1])
    return None


def _step(rhs: Callable[[float, list[float]], list[float]], t: float, y: list[float], dt: float, method: str) -> list[float]:
    n = len(y)
    if method == "euler":
        k1 = rhs(t, y)
        return [y[i] + dt * k1[i] for i in range(n)]
    if method == "midpoint":
        k1 = rhs(t, y)
        ym = [y[i] + 0.5 * dt * k1[i] for i in range(n)]
        k2 = rhs(t + 0.5 * dt, ym)
        return [y[i] + dt * k2[i] for i in range(n)]
    if method == "rk4":
        k1 = rhs(t, y)
        y2 = [y[i] + 0.5 * dt * k1[i] for i in range(n)]
        k2 = rhs(t + 0.5 * dt, y2)
        y3 = [y[i] + 0.5 * dt * k2[i] for i in range(n)]
        k3 = rhs(t + 0.5 * dt, y3)
        y4 = [y[i] + dt * k3[i] for i in range(n)]
        k4 = rhs(t + dt, y4)
        return [y[i] + (dt / 6.0) * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i]) for i in range(n)]
    raise ValueError(f"Unsupported method: {method!r}")


def _run_integration(
    rhs: Callable[[float, list[float]], list[float]],
    y0: list[float],
    t0: float,
    t_end: float,
    dt: float,
    method: str,
    sample_every: int,
) -> tuple[list[dict[str, Any]], list[float], int]:
    if dt <= 0 or t_end < t0:
        raise ValueError("Require dt > 0 and t_end >= t0")
    steps = int(math.ceil((t_end - t0) / dt))
    if steps > 20000:
        raise ValueError(f"Too many integration steps ({steps} > 20000); increase dt")
    t = t0
    y = [float(v) for v in y0]
    traj: list[dict[str, Any]] = [{"t": round(t, 6), "y": [round(v, 8) for v in y]}]
    stride = max(1, sample_every)
    for step_idx in range(1, steps + 1):
        h = min(dt, t_end - t)
        y = _step(rhs, t, y, h, method)
        if any(not math.isfinite(v) for v in y):
            raise ValueError(f"Numerical divergence detected at t={t:.4f}")
        t += h
        if step_idx % stride == 0 or step_idx == steps:
            traj.append({"t": round(t, 6), "y": [round(v, 8) for v in y]})
    return traj, y, steps


def _to_csv(var_names: list[str], traj: list[dict[str, Any]]) -> str:
    header = "t," + ",".join(var_names)
    lines = [header] + [f"{pt['t']}," + ",".join(str(v) for v in pt["y"]) for pt in traj]
    return "\n".join(lines) + "\n"


def integrate_system(
    system: str,
    y0: list[float],
    t_end: float,
    params: dict[str, Any] | None = None,
    t0: float = 0.0,
    dt: float = 0.05,
    method: str = "rk4",
    sample_every: int = 1,
    output_format: str = "json",
) -> dict[str, Any]:
    """Integrate a named preset ODE system."""
    if system not in _SYSTEM_META:
        raise ValueError(f"Unknown system: {system!r}")
    meta = _SYSTEM_META[system]
    if len(y0) != len(meta["vars"]):
        raise ValueError(f"System {system!r} expects {len(meta['vars'])} initial values ({meta['vars']})")
    merged = dict(meta["defaults"])
    if isinstance(params, dict):
        for k, v in params.items():
            merged[k] = float(v)
    rhs = _make_rhs(system, merged)
    inv0 = _invariant_value(system, [float(v) for v in y0], merged)
    traj, y_final, steps = _run_integration(rhs, y0, t0, t_end, dt, method, sample_every)
    inv_end = _invariant_value(system, y_final, merged)
    drift = abs(inv_end - inv0) if (inv0 is not None and inv_end is not None) else None

    out: dict[str, Any] = {
        "system": system,
        "method": method,
        "vars": meta["vars"],
        "steps": steps,
        "final_state": [round(v, 8) for v in y_final],
        "final_named": {meta["vars"][i]: round(y_final[i], 8) for i in range(len(y_final))},
        "conservation_initial": round(inv0, 8) if inv0 is not None else None,
        "conservation_final": round(inv_end, 8) if inv_end is not None else None,
        "conservation_drift": round(drift, 10) if drift is not None else None,
        "sample_count": len(traj),
        "trajectory": traj,
    }
    if output_format == "csv":
        out["csv"] = _to_csv(meta["vars"], traj)
    return out


def integrate_linear_ode(
    a_matrix: list[list[float]],
    y0: list[float],
    t_end: float,
    b_vector: list[float] | None = None,
    dt: float = 0.05,
    method: str = "rk4",
    sample_every: int = 1,
) -> dict[str, Any]:
    """Integrate a coupled linear system dy/dt = A y + b."""
    n = len(y0)
    if len(a_matrix) != n or any(len(r) != n for r in a_matrix):
        raise ValueError(f"a_matrix must be square {n}x{n}")
    bv = [float(x) for x in b_vector] if b_vector is not None else [0.0] * n
    if len(bv) != n:
        raise ValueError("b_vector length must match y0")
    mat = [[float(x) for x in r] for r in a_matrix]

    def rhs(t: float, y: list[float]) -> list[float]:
        return [sum(mat[i][j] * y[j] for j in range(n)) + bv[i] for i in range(n)]

    traj, y_final, steps = _run_integration(rhs, y0, 0.0, t_end, dt, method, sample_every)
    return {
        "dimension": n,
        "method": method,
        "steps": steps,
        "final_state": [round(v, 8) for v in y_final],
        "sample_count": len(traj),
        "trajectory": traj,
    }


def compare_integrators(
    system: str,
    y0: list[float],
    t_end: float,
    dt: float,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare euler, midpoint, and rk4 accuracy/drift on the same system."""
    results: dict[str, Any] = {}
    for m in ("euler", "midpoint", "rk4"):
        res = integrate_system(system, y0, t_end=t_end, params=params, dt=dt, method=m, sample_every=max(1, int((t_end / dt) // 5)))
        results[m] = {
            "final_state": res["final_state"],
            "conservation_drift": res["conservation_drift"],
            "steps": res["steps"],
        }
    return {"system": system, "t_end": t_end, "dt": dt, "comparison": results}


def detect_equilibrium(trajectory: list[dict[str, Any]], var_index: int = 0, tol: float = 1e-3) -> dict[str, Any]:
    """Analyze a trajectory for equilibrium convergence and oscillation peaks."""
    if not isinstance(trajectory, list) or len(trajectory) < 3:
        raise ValueError("trajectory must contain at least 3 points")
    ts = [float(p["t"]) for p in trajectory]
    vs = [float(p["y"][var_index]) for p in trajectory]
    tail_window = max(2, len(vs) // 10)
    tail_vals = vs[-tail_window:]
    spread = max(tail_vals) - min(tail_vals)
    peaks = [
        {"t": ts[i], "value": vs[i]}
        for i in range(1, len(vs) - 1)
        if vs[i] > vs[i - 1] and vs[i] >= vs[i + 1]
    ]
    avg_period = None
    if len(peaks) >= 2:
        gaps = [peaks[i]["t"] - peaks[i - 1]["t"] for i in range(1, len(peaks))]
        avg_period = round(sum(gaps) / len(gaps), 4)
    return {
        "var_index": var_index,
        "min": round(min(vs), 8),
        "max": round(max(vs), 8),
        "final_value": round(vs[-1], 8),
        "tail_spread": round(spread, 8),
        "at_equilibrium": spread <= tol,
        "peak_count": len(peaks),
        "avg_period": avg_period,
        "peaks": peaks[:10],
    }


def list_systems() -> dict[str, Any]:
    """List built-in ODE systems and default parameters."""
    return {"count": len(_SYSTEM_META), "systems": _SYSTEM_META}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "integrate_system":
            res = integrate_system(
                system=str(args["system"]),
                y0=args["y0"],
                t_end=float(args["t_end"]),
                params=args.get("params"),
                t0=float(args.get("t0", 0.0)),
                dt=float(args.get("dt", 0.05)),
                method=str(args.get("method", "rk4")),
                sample_every=int(args.get("sample_every", 1)),
                output_format=str(args.get("output_format", "json")),
            )
        elif tool_name == "integrate_linear_ode":
            res = integrate_linear_ode(
                a_matrix=args["a_matrix"],
                y0=args["y0"],
                t_end=float(args["t_end"]),
                b_vector=args.get("b_vector"),
                dt=float(args.get("dt", 0.05)),
                method=str(args.get("method", "rk4")),
                sample_every=int(args.get("sample_every", 1)),
            )
        elif tool_name == "compare_integrators":
            res = compare_integrators(
                system=str(args["system"]),
                y0=args["y0"],
                t_end=float(args["t_end"]),
                dt=float(args["dt"]),
                params=args.get("params"),
            )
        elif tool_name == "detect_equilibrium":
            res = detect_equilibrium(
                trajectory=args["trajectory"],
                var_index=int(args.get("var_index", 0)),
                tol=float(args.get("tol", 1e-3)),
            )
        elif tool_name == "list_systems":
            res = list_systems()
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RK4 numerical ODE integrator")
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
