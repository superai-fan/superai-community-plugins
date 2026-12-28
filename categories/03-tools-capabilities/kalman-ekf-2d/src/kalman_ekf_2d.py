"""Pure-Python 2D constant-velocity Kalman filter with Mahalanobis gating & NIS."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-kalman-ekf-2d"

Mat = list[list[float]]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "track_2d",
        "description": "Filter 2D [x, y] measurements with constant-velocity Kalman tracker and Mahalanobis gating.",
        "input_schema": {
            "type": "object",
            "properties": {
                "measurements": {"type": "array", "description": "List of [x, y] or null for dropouts."},
                "dt": {"type": "number", "default": 1.0},
                "process_var": {"type": "number", "default": 0.05},
                "meas_var": {"type": "number", "default": 0.25},
                "gate_chi2": {"type": "number", "description": "Optional squared Mahalanobis threshold (e.g. 9.21)."},
                "ground_truth": {"type": "array"},
            },
            "required": ["measurements"],
        },
    },
    {
        "name": "predict_horizon",
        "description": "Project state [x, y, vx, vy] and covariance forward h steps.",
        "input_schema": {
            "type": "object",
            "properties": {
                "state": {"type": "array"},
                "covariance": {"type": "array"},
                "dt": {"type": "number", "default": 1.0},
                "process_var": {"type": "number", "default": 0.05},
                "steps": {"type": "integer", "default": 5},
            },
            "required": ["state"],
        },
    },
    {
        "name": "simulate_track",
        "description": "Generate deterministic 2D constant-velocity track with noise and outlier spikes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "steps": {"type": "integer", "default": 20},
                "dt": {"type": "number", "default": 1.0},
                "vx": {"type": "number", "default": 1.0},
                "vy": {"type": "number", "default": 0.5},
                "noise_std": {"type": "number", "default": 0.5},
                "outliers": {"type": "array", "default": []},
                "outlier_magnitude": {"type": "number", "default": 12.0},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _mat_mul(a: Mat, b: Mat) -> Mat:
    m, k_len, n = len(a), len(a[0]), len(b[0])
    out = [[0.0] * n for _ in range(m)]
    for i in range(m):
        for k in range(k_len):
            aik = a[i][k]
            if aik == 0.0:
                continue
            for j in range(n):
                out[i][j] += aik * b[k][j]
    return out


def _mat_t(a: Mat) -> Mat:
    return [[a[r][c] for r in range(len(a))] for c in range(len(a[0]))]


def _mat_add(a: Mat, b: Mat) -> Mat:
    return [[a[i][j] + b[i][j] for j in range(len(a[0]))] for i in range(len(a))]


def _mat_sub(a: Mat, b: Mat) -> Mat:
    return [[a[i][j] - b[i][j] for j in range(len(a[0]))] for i in range(len(a))]


def _mat_vec(a: Mat, x: Sequence[float]) -> list[float]:
    return [sum(a[i][j] * x[j] for j in range(len(x))) for i in range(len(a))]


def _eye(n: int) -> Mat:
    return [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]


def _inv_2x2(m: Mat) -> Mat:
    det = m[0][0] * m[1][1] - m[0][1] * m[1][0]
    if abs(det) < 1e-15:
        raise ValueError("singular 2x2 innovation covariance")
    inv_d = 1.0 / det
    return [[m[1][1] * inv_d, -m[0][1] * inv_d], [-m[1][0] * inv_d, m[0][0] * inv_d]]


def _cv_matrices(dt: float, q_var: float, r_var: float) -> tuple[Mat, Mat, Mat, Mat]:
    f_mat: Mat = [
        [1.0, 0.0, dt, 0.0],
        [0.0, 1.0, 0.0, dt],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]
    h_mat: Mat = [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
    ]
    dt2 = dt * dt
    dt3 = dt2 * dt / 2.0
    dt4 = dt2 * dt2 / 4.0
    q_mat: Mat = [
        [dt4 * q_var, 0.0, dt3 * q_var, 0.0],
        [0.0, dt4 * q_var, 0.0, dt3 * q_var],
        [dt3 * q_var, 0.0, dt2 * q_var, 0.0],
        [0.0, dt3 * q_var, 0.0, dt2 * q_var],
    ]
    r_mat: Mat = [[r_var, 0.0], [0.0, r_var]]
    return f_mat, h_mat, q_mat, r_mat


def _tool_track_2d(args: dict[str, Any]) -> dict[str, Any]:
    raw_meas = args.get("measurements")
    if not isinstance(raw_meas, list) or not raw_meas:
        raise ValueError("measurements must be a non-empty list of [x, y] or null")
    dt = float(args.get("dt", 1.0))
    q_var = float(args.get("process_var", 0.05))
    r_var = float(args.get("meas_var", 0.25))
    gate_raw = args.get("gate_chi2")
    gate_chi2 = float(gate_raw) if gate_raw is not None else None
    if dt <= 0 or q_var < 0 or r_var <= 0:
        raise ValueError("require dt > 0, process_var >= 0, meas_var > 0")
    if gate_chi2 is not None and gate_chi2 <= 0:
        raise ValueError("gate_chi2 must be > 0")

    f_mat, h_mat, q_mat, r_mat = _cv_matrices(dt, q_var, r_var)
    ft = _mat_t(f_mat)
    ht = _mat_t(h_mat)
    eye4 = _eye(4)

    # Find first non-null measurement for initialization
    first = next((m for m in raw_meas if m is not None), None)
    if first is None:
        raise ValueError("measurements must contain at least one valid [x, y]")
    x_state = [float(first[0]), float(first[1]), 0.0, 0.0]
    p_cov: Mat = [
        [r_var, 0.0, 0.0, 0.0],
        [0.0, r_var, 0.0, 0.0],
        [0.0, 0.0, 10.0, 0.0],
        [0.0, 0.0, 0.0, 10.0],
    ]

    estimates: list[dict[str, Any]] = []
    nis_values: list[float] = []
    gated_count = 0
    dropout_count = 0

    for step, meas in enumerate(raw_meas):
        if step > 0:
            x_state = _mat_vec(f_mat, x_state)
            p_cov = _mat_add(_mat_mul(_mat_mul(f_mat, p_cov), ft), q_mat)

        status = "updated"
        mahal_sq: float | None = None
        if meas is None:
            status = "predicted_only"
            dropout_count += 1
        else:
            if not isinstance(meas, (list, tuple)) or len(meas) != 2:
                raise ValueError(f"measurements[{step}] must be [x, y] or null")
            z = [float(meas[0]), float(meas[1])]
            hx = _mat_vec(h_mat, x_state)
            innov = [z[0] - hx[0], z[1] - hx[1]]
            s_mat = _mat_add(_mat_mul(_mat_mul(h_mat, p_cov), ht), r_mat)
            s_inv = _inv_2x2(s_mat)
            sinv_y = _mat_vec(s_inv, innov)
            mahal_sq = innov[0] * sinv_y[0] + innov[1] * sinv_y[1]

            if step > 0 and gate_chi2 is not None and mahal_sq > gate_chi2:
                status = "gated_outlier"
                gated_count += 1
            else:
                k_gain = _mat_mul(_mat_mul(p_cov, ht), s_inv)
                ky = _mat_vec(k_gain, innov)
                x_state = [x_state[i] + ky[i] for i in range(4)]
                # Joseph form for numerical PSD stability
                ikh = _mat_sub(eye4, _mat_mul(k_gain, h_mat))
                term1 = _mat_mul(_mat_mul(ikh, p_cov), _mat_t(ikh))
                term2 = _mat_mul(_mat_mul(k_gain, r_mat), _mat_t(k_gain))
                p_cov = _mat_add(term1, term2)
                if step > 0:
                    nis_values.append(mahal_sq)

        estimates.append(
            {
                "step": step,
                "status": status,
                "x": round(x_state[0], 6),
                "y": round(x_state[1], 6),
                "vx": round(x_state[2], 6),
                "vy": round(x_state[3], 6),
                "pos_std_x": round(math.sqrt(max(0.0, p_cov[0][0])), 6),
                "pos_std_y": round(math.sqrt(max(0.0, p_cov[1][1])), 6),
                "mahalanobis_sq": round(mahal_sq, 6) if mahal_sq is not None else None,
            }
        )

    mean_nis = (sum(nis_values) / len(nis_values)) if nis_values else None
    result: dict[str, Any] = {
        "step_count": len(raw_meas),
        "updated_count": len(raw_meas) - gated_count - dropout_count,
        "gated_outliers": gated_count,
        "dropouts": dropout_count,
        "mean_nis": round(mean_nis, 6) if mean_nis is not None else None,
        "nis_consistent_95": (0.2 <= mean_nis <= 5.5) if mean_nis is not None else None,
        "final_state": [round(v, 6) for v in x_state],
        "final_covariance": [[round(v, 8) for v in row] for row in p_cov],
        "estimates": estimates,
    }

    gt = args.get("ground_truth")
    if isinstance(gt, list) and len(gt) == len(raw_meas):
        f_err = sum((estimates[i]["x"] - float(gt[i][0])) ** 2 + (estimates[i]["y"] - float(gt[i][1])) ** 2 for i in range(len(gt)))
        result["rmse_filtered"] = round(math.sqrt(f_err / len(gt)), 6)
        raw_pairs = [(raw_meas[i], gt[i]) for i in range(len(gt)) if raw_meas[i] is not None]
        if raw_pairs:
            r_err = sum((float(m[0]) - float(g[0])) ** 2 + (float(m[1]) - float(g[1])) ** 2 for m, g in raw_pairs)
            result["rmse_raw"] = round(math.sqrt(r_err / len(raw_pairs)), 6)

    return result


def _tool_predict_horizon(args: dict[str, Any]) -> dict[str, Any]:
    raw_st = args.get("state")
    if not isinstance(raw_st, list) or len(raw_st) != 4:
        raise ValueError("state must be [x, y, vx, vy]")
    x_state = [float(v) for v in raw_st]
    raw_cov = args.get("covariance")
    if raw_cov is not None:
        if not isinstance(raw_cov, list) or len(raw_cov) != 4 or any(len(r) != 4 for r in raw_cov):
            raise ValueError("covariance must be a 4x4 matrix")
        p_cov: Mat = [[float(v) for v in r] for r in raw_cov]
    else:
        p_cov = [[0.25 if i == j else 0.0 for j in range(4)] for i in range(4)]
    dt = float(args.get("dt", 1.0))
    q_var = float(args.get("process_var", 0.05))
    steps = int(args.get("steps", 5))
    if dt <= 0 or q_var < 0 or steps < 1 or steps > 200:
        raise ValueError("invalid horizon parameters")

    f_mat, _, q_mat, _ = _cv_matrices(dt, q_var, 1.0)
    ft = _mat_t(f_mat)
    preds: list[dict[str, Any]] = []
    for s in range(1, steps + 1):
        x_state = _mat_vec(f_mat, x_state)
        p_cov = _mat_add(_mat_mul(_mat_mul(f_mat, p_cov), ft), q_mat)
        preds.append(
            {
                "step": s,
                "x": round(x_state[0], 6),
                "y": round(x_state[1], 6),
                "vx": round(x_state[2], 6),
                "vy": round(x_state[3], 6),
                "pos_std_x": round(math.sqrt(max(0.0, p_cov[0][0])), 6),
                "pos_std_y": round(math.sqrt(max(0.0, p_cov[1][1])), 6),
            }
        )
    return {"steps": steps, "dt": dt, "predictions": preds}


def _tool_simulate(args: dict[str, Any]) -> dict[str, Any]:
    steps = int(args.get("steps", 20))
    dt = float(args.get("dt", 1.0))
    vx = float(args.get("vx", 1.0))
    vy = float(args.get("vy", 0.5))
    noise_std = float(args.get("noise_std", 0.5))
    outlier_mag = float(args.get("outlier_magnitude", 12.0))
    outliers = {int(i) for i in args.get("outliers", [])}
    seed = int(args.get("seed", 42))
    if steps < 2 or steps > 500 or dt <= 0 or noise_std < 0:
        raise ValueError("invalid simulation parameters")

    rng = random.Random(seed)
    truth: list[list[float]] = []
    meas: list[list[float]] = []
    for i in range(steps):
        tx = i * dt * vx
        ty = i * dt * vy
        truth.append([round(tx, 6), round(ty, 6)])
        mx = tx + rng.gauss(0.0, noise_std)
        my = ty + rng.gauss(0.0, noise_std)
        if i in outliers:
            mx += outlier_mag
            my -= outlier_mag
        meas.append([round(mx, 6), round(my, 6)])
    return {"seed": seed, "steps": steps, "dt": dt, "truth": truth, "measurements": meas}


_DISPATCH = {
    "track_2d": _tool_track_2d,
    "predict_horizon": _tool_predict_horizon,
    "simulate_track": _tool_simulate,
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
    except (ValueError, TypeError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="kalman_ekf_2d")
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
