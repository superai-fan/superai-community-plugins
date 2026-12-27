"""Pure-Python 2D closed-contour Fourier descriptor and epicycle toolkit."""

from __future__ import annotations

import argparse
import cmath
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-fourier-epicycle"

Point = tuple[float, float]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_descriptors",
        "description": "Resample a 2D closed contour and compute complex DFT epicycle harmonics.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "samples": {"type": "integer", "default": 64},
                "top_k": {"type": "integer", "default": 12},
            },
            "required": ["points"],
        },
    },
    {
        "name": "normalize_descriptors",
        "description": "Compute translation/scale/rotation-invariant Fourier descriptor vector.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "samples": {"type": "integer", "default": 64},
                "harmonics": {"type": "integer", "default": 10},
            },
            "required": ["points"],
        },
    },
    {
        "name": "reconstruct_contour",
        "description": "Reconstruct 2D contour from top-K epicycles and compute RMSE error.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "samples": {"type": "integer", "default": 64},
                "k": {"type": "integer", "default": 8},
            },
            "required": ["points"],
        },
    },
    {
        "name": "compare_shapes",
        "description": "Compare two 2D closed contours using invariant Fourier descriptors.",
        "input_schema": {
            "type": "object",
            "properties": {
                "shape_a": {"type": "array"},
                "shape_b": {"type": "array"},
                "samples": {"type": "integer", "default": 64},
                "harmonics": {"type": "integer", "default": 10},
            },
            "required": ["shape_a", "shape_b"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_contour(raw: Any, label: str = "points") -> list[Point]:
    if not isinstance(raw, list) or len(raw) < 3:
        raise ValueError(f"{label} must contain at least 3 [x, y] vertices")
    pts: list[Point] = []
    for i, item in enumerate(raw):
        if isinstance(item, dict) and "x" in item and "y" in item:
            xv, yv = item["x"], item["y"]
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            xv, yv = item[0], item[1]
        else:
            raise ValueError(f"{label}[{i}] must be [x, y]")
        if isinstance(xv, bool) or isinstance(yv, bool):
            raise ValueError(f"{label}[{i}] must be numeric")
        if not isinstance(xv, (int, float)) or not isinstance(yv, (int, float)):
            raise ValueError(f"{label}[{i}] must be numeric")
        xf, yf = float(xv), float(yv)
        if not (math.isfinite(xf) and math.isfinite(yf)):
            raise ValueError(f"{label}[{i}] must be finite")
        pts.append((xf, yf))
    if len(pts) >= 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= 1e-12:
        pts.pop()
    if len(pts) < 3:
        raise ValueError(f"{label} must have at least 3 distinct vertices")
    return pts


def _resample_closed_contour(pts: Sequence[Point], n_samples: int) -> list[complex]:
    n = len(pts)
    seg_lens = [math.hypot(pts[(i + 1) % n][0] - pts[i][0], pts[(i + 1) % n][1] - pts[i][1]) for i in range(n)]
    perimeter = sum(seg_lens)
    if perimeter <= 1e-12:
        raise ValueError("contour has zero perimeter")
    cum = [0.0]
    for sl in seg_lens:
        cum.append(cum[-1] + sl)

    out: list[complex] = []
    seg_idx = 0
    for k in range(n_samples):
        target = (k * perimeter) / n_samples
        while seg_idx < n - 1 and cum[seg_idx + 1] < target:
            seg_idx += 1
        sl = seg_lens[seg_idx]
        t = (target - cum[seg_idx]) / sl if sl > 1e-12 else 0.0
        a = pts[seg_idx]
        b = pts[(seg_idx + 1) % n]
        out.append(complex(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    return out


def _dft_signed(z: Sequence[complex]) -> list[tuple[int, complex]]:
    n = len(z)
    coeffs: list[tuple[int, complex]] = []
    half = n // 2
    for freq in range(-half, n - half):
        acc = 0j
        for t, zt in enumerate(z):
            angle = -2.0 * math.pi * freq * t / n
            acc += zt * cmath.exp(1j * angle)
        coeffs.append((freq, acc / n))
    return coeffs


def _idft_from_coeffs(coeffs: Sequence[tuple[int, complex]], n_samples: int) -> list[complex]:
    out: list[complex] = []
    for t in range(n_samples):
        acc = 0j
        for freq, c in coeffs:
            angle = 2.0 * math.pi * freq * t / n_samples
            acc += c * cmath.exp(1j * angle)
        out.append(acc)
    return out


def _normalized_vector(pts: Sequence[Point], n_samples: int, harmonics: int) -> tuple[list[float], float]:
    z = _resample_closed_contour(pts, n_samples)
    coeffs = dict(_dft_signed(z))
    # Fundamental amplitude: max(|Z_{+1}|, |Z_{-1}|) handles CW vs CCW contour orientation
    z_pos = abs(coeffs.get(1, 0j))
    z_neg = abs(coeffs.get(-1, 0j))
    cw_oriented = z_neg > z_pos
    scale = max(z_pos, z_neg)
    if scale <= 1e-12:
        raise ValueError("fundamental harmonic is zero; degenerate contour")

    vec: list[float] = []
    for k in range(2, harmonics + 1):
        p_idx = -k if cw_oriented else k
        n_idx = k if cw_oriented else -k
        vec.append(abs(coeffs.get(p_idx, 0j)) / scale)
        vec.append(abs(coeffs.get(n_idx, 0j)) / scale)
    return vec, scale


def _validate_samples(raw: Any, default: int = 64) -> int:
    val = default if raw is None else raw
    if isinstance(val, bool) or not isinstance(val, int) or val < 8 or val > 512:
        raise ValueError("samples must be an integer between 8 and 512")
    return val


def _tool_extract(args: dict[str, Any]) -> dict[str, Any]:
    pts = _parse_contour(args.get("points"))
    n_samples = _validate_samples(args.get("samples"), 64)
    top_k = int(args.get("top_k", 12))
    z = _resample_closed_contour(pts, n_samples)
    coeffs = _dft_signed(z)
    ranked = sorted(coeffs, key=lambda pair: -abs(pair[1]))
    total_energy = sum(abs(c) ** 2 for _, c in coeffs)
    kept = ranked[: max(1, min(top_k, len(ranked)))]
    kept_energy = sum(abs(c) ** 2 for _, c in kept)
    epicycles = [
        {
            "freq": freq,
            "re": round(c.real, 9),
            "im": round(c.imag, 9),
            "amplitude": round(abs(c), 9),
            "phase_rad": round(cmath.phase(c), 9),
        }
        for freq, c in kept
    ]
    return {
        "samples": n_samples,
        "returned_count": len(epicycles),
        "energy_captured_ratio": round(kept_energy / total_energy, 6) if total_energy > 0 else 1.0,
        "epicycles": epicycles,
    }


def _tool_normalize(args: dict[str, Any]) -> dict[str, Any]:
    pts = _parse_contour(args.get("points"))
    n_samples = _validate_samples(args.get("samples"), 64)
    harmonics = int(args.get("harmonics", 10))
    if harmonics < 2 or harmonics >= n_samples // 2:
        raise ValueError(f"harmonics must be between 2 and {n_samples // 2 - 1}")
    vec, scale = _normalized_vector(pts, n_samples, harmonics)
    return {
        "samples": n_samples,
        "harmonics": harmonics,
        "fundamental_scale": round(scale, 9),
        "descriptor_length": len(vec),
        "descriptor": [round(v, 9) for v in vec],
    }


def _tool_reconstruct(args: dict[str, Any]) -> dict[str, Any]:
    pts = _parse_contour(args.get("points"))
    n_samples = _validate_samples(args.get("samples"), 64)
    k = int(args.get("k", 8))
    if k < 1:
        raise ValueError("k must be >= 1")
    z = _resample_closed_contour(pts, n_samples)
    coeffs = _dft_signed(z)
    ranked = sorted(coeffs, key=lambda pair: -abs(pair[1]))
    kept = ranked[: min(k, len(ranked))]
    recon = _idft_from_coeffs(kept, n_samples)
    err_sq = sum(abs(z[i] - recon[i]) ** 2 for i in range(n_samples))
    rmse = math.sqrt(err_sq / n_samples)
    return {
        "samples": n_samples,
        "harmonics_used": len(kept),
        "rmse": round(rmse, 9),
        "points": [[round(p.real, 6), round(p.imag, 6)] for p in recon],
    }


def _tool_compare(args: dict[str, Any]) -> dict[str, Any]:
    shape_a = _parse_contour(args.get("shape_a"), "shape_a")
    shape_b = _parse_contour(args.get("shape_b"), "shape_b")
    n_samples = _validate_samples(args.get("samples"), 64)
    harmonics = int(args.get("harmonics", 10))
    if harmonics < 2 or harmonics >= n_samples // 2:
        raise ValueError(f"harmonics must be between 2 and {n_samples // 2 - 1}")
    va, _ = _normalized_vector(shape_a, n_samples, harmonics)
    vb, _ = _normalized_vector(shape_b, n_samples, harmonics)
    dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(va, vb)))
    na = math.sqrt(sum(a * a for a in va))
    nb = math.sqrt(sum(b * b for b in vb))
    cos_sim = (sum(a * b for a, b in zip(va, vb)) / (na * nb)) if (na > 1e-12 and nb > 1e-12) else 1.0
    return {
        "harmonics": harmonics,
        "distance": round(dist, 9),
        "cosine_similarity": round(cos_sim, 9),
        "is_similar": dist < 0.15,
    }


_DISPATCH = {
    "extract_descriptors": _tool_extract,
    "normalize_descriptors": _tool_normalize,
    "reconstruct_contour": _tool_reconstruct,
    "compare_shapes": _tool_compare,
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
    parser = argparse.ArgumentParser(prog="fourier_epicycle")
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
