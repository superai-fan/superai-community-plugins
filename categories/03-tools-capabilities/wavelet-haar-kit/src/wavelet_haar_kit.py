"""Pure-Python 1D/2D Haar and Daubechies-4 DWT/IDWT and denoising toolkit."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-wavelet-haar-kit"

_INV_SQRT2 = 1.0 / math.sqrt(2.0)

# Orthonormal Daubechies-4 (D4) scaling and wavelet filter coefficients
_S3 = math.sqrt(3.0)
_DB4_D = 4.0 * math.sqrt(2.0)
_DB4_H = ((1.0 + _S3) / _DB4_D, (3.0 + _S3) / _DB4_D, (3.0 - _S3) / _DB4_D, (1.0 - _S3) / _DB4_D)
_DB4_G = (_DB4_H[3], -_DB4_H[2], _DB4_H[1], -_DB4_H[0])

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "dwt_1d",
        "description": "Compute multi-level 1D Haar or DB4 DWT and verify IDWT round-trip.",
        "input_schema": {
            "type": "object",
            "properties": {
                "signal": {"type": "array"},
                "wavelet": {"type": "string", "enum": ["haar", "db4"], "default": "haar"},
                "levels": {"type": "integer", "default": 1},
            },
            "required": ["signal"],
        },
    },
    {
        "name": "dwt_2d_haar",
        "description": "Compute 2D separable Haar DWT into LL, LH, HL, HH sub-bands.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "denoise_1d",
        "description": "Denoise a 1D signal via wavelet soft/hard threshold shrinkage.",
        "input_schema": {
            "type": "object",
            "properties": {
                "signal": {"type": "array"},
                "wavelet": {"type": "string", "enum": ["haar", "db4"], "default": "haar"},
                "levels": {"type": "integer", "default": 2},
                "mode": {"type": "string", "enum": ["soft", "hard"], "default": "soft"},
                "threshold": {"type": "number"},
            },
            "required": ["signal"],
        },
    },
    {
        "name": "energy_compaction",
        "description": "Evaluate retained energy and RMSE when keeping top-K% wavelet coefficients.",
        "input_schema": {
            "type": "object",
            "properties": {
                "signal": {"type": "array"},
                "wavelet": {"type": "string", "enum": ["haar", "db4"], "default": "haar"},
                "levels": {"type": "integer", "default": 2},
                "keep_ratios": {"type": "array", "default": [0.1, 0.25, 0.5, 1.0]},
            },
            "required": ["signal"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_1d(raw: Any, label: str = "signal", min_len: int = 2) -> list[float]:
    if not isinstance(raw, list) or len(raw) < min_len:
        raise ValueError(f"{label} must be a list of at least {min_len} numbers")
    out: list[float] = []
    for i, x in enumerate(raw):
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise ValueError(f"{label}[{i}] must be numeric")
        fv = float(x)
        if not math.isfinite(fv):
            raise ValueError(f"{label}[{i}] must be finite")
        out.append(fv)
    return out


def _haar_fwd_step(x: Sequence[float]) -> tuple[list[float], list[float]]:
    n = len(x)
    half = n // 2
    approx = [(x[2 * i] + x[2 * i + 1]) * _INV_SQRT2 for i in range(half)]
    detail = [(x[2 * i] - x[2 * i + 1]) * _INV_SQRT2 for i in range(half)]
    return approx, detail


def _haar_inv_step(approx: Sequence[float], detail: Sequence[float]) -> list[float]:
    out: list[float] = []
    for a, d in zip(approx, detail):
        out.append((a + d) * _INV_SQRT2)
        out.append((a - d) * _INV_SQRT2)
    return out


def _db4_fwd_step(x: Sequence[float]) -> tuple[list[float], list[float]]:
    n = len(x)
    half = n // 2
    approx: list[float] = []
    detail: list[float] = []
    for i in range(half):
        base = 2 * i
        a = sum(_DB4_H[k] * x[(base + k) % n] for k in range(4))
        d = sum(_DB4_G[k] * x[(base + k) % n] for k in range(4))
        approx.append(a)
        detail.append(d)
    return approx, detail


def _db4_inv_step(approx: Sequence[float], detail: Sequence[float]) -> list[float]:
    half = len(approx)
    n = 2 * half
    out = [0.0] * n
    for i in range(half):
        base = 2 * i
        ai = approx[i]
        di = detail[i]
        for k in range(4):
            idx = (base + k) % n
            out[idx] += _DB4_H[k] * ai + _DB4_G[k] * di
    return out


def _dwt_forward_1d(sig: Sequence[float], wavelet: str, levels: int) -> tuple[list[float], list[list[float]]]:
    if wavelet not in {"haar", "db4"}:
        raise ValueError("wavelet must be 'haar' or 'db4'")
    min_req = 2 if wavelet == "haar" else 4
    cur = list(sig)
    details: list[list[float]] = []
    for lvl in range(levels):
        if len(cur) % 2 != 0:
            raise ValueError(f"signal length at level {lvl + 1} ({len(cur)}) must be even")
        if len(cur) < min_req:
            raise ValueError(f"signal too short for level {lvl + 1} with {wavelet} wavelet")
        if wavelet == "haar":
            cur, d = _haar_fwd_step(cur)
        else:
            cur, d = _db4_fwd_step(cur)
        details.append(d)
    return cur, details


def _dwt_inverse_1d(approx: Sequence[float], details: Sequence[Sequence[float]], wavelet: str) -> list[float]:
    cur = list(approx)
    for d in reversed(details):
        if wavelet == "haar":
            cur = _haar_inv_step(cur, d)
        else:
            cur = _db4_inv_step(cur, d)
    return cur


def _rmse(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)) / len(a))


def _shrink(val: float, thresh: float, mode: str) -> float:
    if mode == "hard":
        return val if abs(val) >= thresh else 0.0
    if abs(val) <= thresh:
        return 0.0
    return math.copysign(abs(val) - thresh, val)


def _energy(vals: Sequence[float]) -> float:
    return sum(v * v for v in vals)


def _round_mat(mat: Sequence[Sequence[float]]) -> list[list[float]]:
    return [[round(x, 8) for x in row] for row in mat]


def _tool_dwt_1d(args: dict[str, Any]) -> dict[str, Any]:
    sig = _parse_1d(args.get("signal"), min_len=2)
    wavelet = str(args.get("wavelet", "haar"))
    levels = int(args.get("levels", 1))
    if levels < 1:
        raise ValueError("levels must be >= 1")
    approx, details = _dwt_forward_1d(sig, wavelet, levels)
    recon = _dwt_inverse_1d(approx, details, wavelet)
    sig_e = _energy(sig)
    approx_e = _energy(approx)
    return {
        "wavelet": wavelet,
        "levels": levels,
        "input_length": len(sig),
        "approx": [round(v, 9) for v in approx],
        "details": [[round(v, 9) for v in d] for d in details],
        "approx_energy_ratio": round(approx_e / sig_e, 6) if sig_e > 1e-15 else 1.0,
        "roundtrip_rmse": round(_rmse(sig, recon), 12),
    }


def _tool_dwt_2d_haar(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("matrix")
    if not isinstance(raw, list) or not raw or not all(isinstance(r, list) for r in raw):
        raise ValueError("matrix must be a non-empty 2D list")
    rows = len(raw)
    cols = len(raw[0])
    if rows % 2 != 0 or cols % 2 != 0 or any(len(r) != cols for r in raw):
        raise ValueError("matrix dimensions must be equal-length positive even integers")
    mat = [[float(v) for v in row] for row in raw]

    # Transform rows then columns
    row_a: list[list[float]] = []
    row_d: list[list[float]] = []
    for r in range(rows):
        a, d = _haar_fwd_step(mat[r])
        row_a.append(a)
        row_d.append(d)

    hr, hc = rows // 2, cols // 2
    ll = [[0.0] * hc for _ in range(hr)]
    hl = [[0.0] * hc for _ in range(hr)]
    lh = [[0.0] * hc for _ in range(hr)]
    hh = [[0.0] * hc for _ in range(hr)]
    for c in range(hc):
        ca, cd = _haar_fwd_step([row_a[r][c] for r in range(rows)])
        da, dd = _haar_fwd_step([row_d[r][c] for r in range(rows)])
        for r in range(hr):
            ll[r][c] = ca[r]
            lh[r][c] = cd[r]
            hl[r][c] = da[r]
            hh[r][c] = dd[r]

    # Verify inverse reconstruction
    rec_a = [[0.0] * hc for _ in range(rows)]
    rec_d = [[0.0] * hc for _ in range(rows)]
    for c in range(hc):
        col_a = _haar_inv_step([ll[r][c] for r in range(hr)], [lh[r][c] for r in range(hr)])
        col_d = _haar_inv_step([hl[r][c] for r in range(hr)], [hh[r][c] for r in range(hr)])
        for r in range(rows):
            rec_a[r][c] = col_a[r]
            rec_d[r][c] = col_d[r]
    recon = [_haar_inv_step(rec_a[r], rec_d[r]) for r in range(rows)]
    mse = sum((mat[r][c] - recon[r][c]) ** 2 for r in range(rows) for c in range(cols)) / (rows * cols)
    total_e = sum(mat[r][c] ** 2 for r in range(rows) for c in range(cols))
    ll_e = sum(ll[r][c] ** 2 for r in range(hr) for c in range(hc))
    return {
        "shape": [rows, cols],
        "ll_energy_ratio": round(ll_e / total_e, 6) if total_e > 1e-15 else 1.0,
        "roundtrip_rmse": round(math.sqrt(mse), 12),
        "LL": _round_mat(ll),
        "LH": _round_mat(lh),
        "HL": _round_mat(hl),
        "HH": _round_mat(hh),
    }


def _tool_denoise_1d(args: dict[str, Any]) -> dict[str, Any]:
    sig = _parse_1d(args.get("signal"), min_len=4)
    wavelet = str(args.get("wavelet", "haar"))
    levels = int(args.get("levels", 1))
    mode = str(args.get("mode", "soft"))
    if mode not in {"soft", "hard"}:
        raise ValueError("mode must be 'soft' or 'hard'")
    approx, details = _dwt_forward_1d(sig, wavelet, levels)

    if args.get("threshold") is not None:
        thresh = float(args["threshold"])
        if thresh < 0:
            raise ValueError("threshold must be >= 0")
    else:
        # VisuShrink universal threshold from MAD of finest detail level
        d1 = sorted(abs(v) for v in details[0])
        med = d1[len(d1) // 2]
        sigma = med / 0.6745
        thresh = sigma * math.sqrt(2.0 * math.log(max(2, len(sig))))

    shrunk_details: list[list[float]] = []
    zeroed = 0
    total_d = 0
    for d in details:
        sd = [_shrink(v, thresh, mode) for v in d]
        zeroed += sum(1 for v in sd if v == 0.0)
        total_d += len(sd)
        shrunk_details.append(sd)

    denoised = _dwt_inverse_1d(approx, shrunk_details, wavelet)
    return {
        "wavelet": wavelet,
        "levels": levels,
        "mode": mode,
        "threshold": round(thresh, 9),
        "detail_coeffs_total": total_d,
        "detail_coeffs_zeroed": zeroed,
        "sparsity_ratio": round(zeroed / total_d, 6) if total_d > 0 else 0.0,
        "diff_rmse": round(_rmse(sig, denoised), 9),
        "output": [round(v, 9) for v in denoised],
    }


def _tool_energy_compaction(args: dict[str, Any]) -> dict[str, Any]:
    sig = _parse_1d(args.get("signal"), min_len=4)
    wavelet = str(args.get("wavelet", "haar"))
    levels = int(args.get("levels", 1))
    keep_ratios = args.get("keep_ratios", [0.1, 0.25, 0.5, 1.0])
    if not isinstance(keep_ratios, list) or not keep_ratios:
        raise ValueError("keep_ratios must be a non-empty list")
    approx, details = _dwt_forward_1d(sig, wavelet, levels)
    flat: list[float] = list(approx)
    for d in details:
        flat.extend(d)
    total_e = _energy(flat)
    abs_sorted = sorted((abs(v) for v in flat), reverse=True)
    n = len(abs_sorted)

    curve: list[dict[str, Any]] = []
    for ratio in keep_ratios:
        r = float(ratio)
        if not (0.0 < r <= 1.0):
            raise ValueError("keep_ratios entries must be in (0, 1]")
        k = max(1, min(n, int(math.ceil(r * n))))
        kept_e = sum(v * v for v in abs_sorted[:k])
        retained = kept_e / total_e if total_e > 1e-15 else 1.0
        err_rmse = math.sqrt(max(0.0, total_e - kept_e) / len(sig))
        curve.append(
            {
                "keep_ratio": round(r, 4),
                "coeffs_kept": k,
                "energy_retained": round(retained, 6),
                "approx_rmse": round(err_rmse, 9),
            }
        )
    return {
        "wavelet": wavelet,
        "levels": levels,
        "total_coeffs": n,
        "total_energy": round(total_e, 9),
        "curve": curve,
    }


_DISPATCH = {
    "dwt_1d": _tool_dwt_1d,
    "dwt_2d_haar": _tool_dwt_2d_haar,
    "denoise_1d": _tool_denoise_1d,
    "energy_compaction": _tool_energy_compaction,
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
    parser = argparse.ArgumentParser(prog="wavelet_haar_kit")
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
