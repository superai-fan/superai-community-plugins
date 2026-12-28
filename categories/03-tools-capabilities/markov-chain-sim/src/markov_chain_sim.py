"""Pure-Python discrete-time Markov chain analyzer and simulator."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter
from typing import Any, Sequence

PLUGIN_ID = "superai-markov-chain-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_chain",
        "description": "Validate row-stochastic matrix and classify absorbing/transient states.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "states": {"type": "array"},
                "tol": {"type": "number", "default": 1e-6},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "stationary_distribution",
        "description": "Compute stationary distribution via power iteration.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "states": {"type": "array"},
                "max_iter": {"type": "integer", "default": 2000},
                "tol": {"type": "number", "default": 1e-10},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "n_step_transition",
        "description": "Compute P^n matrix and evolve an initial state distribution.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "steps": {"type": "integer", "minimum": 0},
                "initial": {"type": "array"},
                "states": {"type": "array"},
            },
            "required": ["matrix", "steps"],
        },
    },
    {
        "name": "absorbing_analysis",
        "description": "Compute fundamental matrix N=(I-Q)^-1, expected steps, and absorption probs.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "states": {"type": "array"},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "simulate_trajectory",
        "description": "Simulate a seeded discrete-time Markov chain trajectory.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "states": {"type": "array"},
                "start_index": {"type": "integer", "default": 0},
                "steps": {"type": "integer", "default": 50},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["matrix"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_matrix(raw: Any, tol: float = 1e-6) -> list[list[float]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("matrix must be a non-empty square 2D array")
    n = len(raw)
    mat: list[list[float]] = []
    for i, row in enumerate(raw):
        if not isinstance(row, list) or len(row) != n:
            raise ValueError(f"row {i} must have length {n}")
        parsed_row: list[float] = []
        for j, val in enumerate(row):
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(f"matrix[{i}][{j}] must be numeric")
            fv = float(val)
            if not math.isfinite(fv) or fv < -tol:
                raise ValueError(f"matrix[{i}][{j}] must be finite and >= 0")
            parsed_row.append(max(0.0, fv))
        row_sum = sum(parsed_row)
        if abs(row_sum - 1.0) > tol:
            raise ValueError(f"row {i} sums to {row_sum:.8f}, expected 1.0 within tol={tol}")
        if row_sum <= 0.0:
            raise ValueError(f"row {i} cannot be all zeros")
        mat.append([v / row_sum for v in parsed_row])
    return mat


def _parse_states(raw: Any, n: int) -> list[str]:
    if raw is None:
        return [f"S{i}" for i in range(n)]
    if not isinstance(raw, list) or len(raw) != n:
        raise ValueError(f"states must be a list of {n} labels")
    return [str(s) for s in raw]


def _parse_initial(raw: Any, n: int, tol: float = 1e-6) -> list[float]:
    if raw is None:
        return [1.0] + [0.0] * (n - 1)
    if not isinstance(raw, list) or len(raw) != n:
        raise ValueError(f"initial must be a list of length {n}")
    vals = []
    for i, x in enumerate(raw):
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise ValueError(f"initial[{i}] must be numeric")
        fv = float(x)
        if not math.isfinite(fv) or fv < -tol:
            raise ValueError(f"initial[{i}] must be finite and >= 0")
        vals.append(max(0.0, fv))
    total = sum(vals)
    if abs(total - 1.0) > tol:
        raise ValueError(f"initial distribution sums to {total:.8f}, expected 1.0")
    return [v / total for v in vals]


def _mat_mul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    n = len(a)
    m = len(b[0])
    k_len = len(b)
    out = [[0.0] * m for _ in range(n)]
    for i in range(n):
        for k in range(k_len):
            aik = a[i][k]
            if aik == 0.0:
                continue
            for j in range(m):
                out[i][j] += aik * b[k][j]
    return out


def _mat_pow(mat: list[list[float]], power: int) -> list[list[float]]:
    n = len(mat)
    res = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    base = [row[:] for row in mat]
    exp = power
    while exp > 0:
        if exp & 1:
            res = _mat_mul(res, base)
        exp >>= 1
        if exp > 0:
            base = _mat_mul(base, base)
    return res


def _vec_mat(vec: Sequence[float], mat: list[list[float]]) -> list[float]:
    n = len(vec)
    out = [0.0] * n
    for i, vi in enumerate(vec):
        if vi == 0.0:
            continue
        row = mat[i]
        for j in range(n):
            out[j] += vi * row[j]
    return out


def _invert_matrix(mat: list[list[float]]) -> list[list[float]]:
    n = len(mat)
    aug = [mat[i][:] + [1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-12:
            raise ValueError("matrix (I - Q) is singular; chain may contain closed transient classes")
        if pivot != col:
            aug[col], aug[pivot] = aug[pivot], aug[col]
        diag = aug[col][col]
        for j in range(2 * n):
            aug[col][j] /= diag
        for r in range(n):
            if r == col:
                continue
            factor = aug[r][col]
            if factor == 0.0:
                continue
            for j in range(2 * n):
                aug[r][j] -= factor * aug[col][j]
    return [row[n:] for row in aug]


def _bfs_reachable(adj: list[list[int]], start: int) -> set[int]:
    seen = {start}
    stack = [start]
    while stack:
        cur = stack.pop()
        for nxt in adj[cur]:
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


def _find_absorbing(mat: list[list[float]], eps: float = 1e-12) -> list[int]:
    return [i for i, row in enumerate(mat) if abs(row[i] - 1.0) <= eps]


def _is_irreducible(mat: list[list[float]], eps: float = 1e-12) -> bool:
    n = len(mat)
    adj = [[j for j, val in enumerate(row) if val > eps] for row in mat]
    for s in range(n):
        if len(_bfs_reachable(adj, s)) != n:
            return False
    return True


def _tool_validate_chain(args: dict[str, Any]) -> dict[str, Any]:
    tol = float(args.get("tol", 1e-6))
    mat = _parse_matrix(args.get("matrix"), tol=tol)
    n = len(mat)
    states = _parse_states(args.get("states"), n)
    absorbing = _find_absorbing(mat)
    self_loops = [i for i in range(n) if mat[i][i] > 1e-12]
    row_sums = [round(sum(row), 9) for row in mat]
    return {
        "valid": True,
        "state_count": n,
        "states": states,
        "row_sums": row_sums,
        "absorbing_indices": absorbing,
        "absorbing_states": [states[i] for i in absorbing],
        "is_absorbing_chain": bool(absorbing),
        "is_irreducible": _is_irreducible(mat),
        "self_loop_states": [states[i] for i in self_loops],
    }


def _tool_stationary(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_matrix(args.get("matrix"))
    n = len(mat)
    states = _parse_states(args.get("states"), n)
    max_iter = args.get("max_iter", 2000)
    tol = float(args.get("tol", 1e-10))
    if isinstance(max_iter, bool) or not isinstance(max_iter, int) or max_iter < 1:
        raise ValueError("max_iter must be a positive integer")

    dist = [1.0 / n] * n
    converged = False
    iterations = 0
    residual = 0.0
    for it in range(1, max_iter + 1):
        nxt = _vec_mat(dist, mat)
        residual = sum(abs(nxt[j] - dist[j]) for j in range(n))
        dist = nxt
        iterations = it
        if residual <= tol:
            converged = True
            break

    total = sum(dist)
    dist = [v / total for v in dist]
    return {
        "states": states,
        "stationary": [round(v, 9) for v in dist],
        "by_state": {states[i]: round(dist[i], 9) for i in range(n)},
        "converged": converged,
        "iterations": iterations,
        "residual_l1": round(residual, 12),
        "is_irreducible": _is_irreducible(mat),
    }


def _tool_n_step(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_matrix(args.get("matrix"))
    steps = args.get("steps")
    if isinstance(steps, bool) or not isinstance(steps, int) or steps < 0:
        raise ValueError("steps must be a non-negative integer")
    n = len(mat)
    states = _parse_states(args.get("states"), n)
    init = _parse_initial(args.get("initial"), n)
    pn = _mat_pow(mat, steps)
    final_dist = _vec_mat(init, pn)
    return {
        "steps": steps,
        "states": states,
        "initial": [round(v, 9) for v in init],
        "distribution": [round(v, 9) for v in final_dist],
        "by_state": {states[i]: round(final_dist[i], 9) for i in range(n)},
        "transition_matrix": [[round(v, 9) for v in row] for row in pn],
    }


def _tool_absorbing(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_matrix(args.get("matrix"))
    n = len(mat)
    states = _parse_states(args.get("states"), n)
    absorbing = _find_absorbing(mat)
    if not absorbing:
        raise ValueError("chain has no absorbing states (row with P[i][i] == 1)")
    abs_set = set(absorbing)
    transient = [i for i in range(n) if i not in abs_set]
    if not transient:
        raise ValueError("all states are absorbing; no transient states to analyze")

    q_mat = [[mat[i][j] for j in transient] for i in transient]
    r_mat = [[mat[i][j] for j in absorbing] for i in transient]
    i_minus_q = [
        [(1.0 if i == j else 0.0) - q_mat[i][j] for j in range(len(transient))]
        for i in range(len(transient))
    ]
    fund = _invert_matrix(i_minus_q)
    expected_steps = [sum(row) for row in fund]
    abs_probs = _mat_mul(fund, r_mat)

    return {
        "transient_states": [states[i] for i in transient],
        "absorbing_states": [states[i] for i in absorbing],
        "fundamental_matrix": [[round(v, 9) for v in row] for row in fund],
        "expected_steps": {states[transient[i]]: round(expected_steps[i], 9) for i in range(len(transient))},
        "absorption_probabilities": {
            states[transient[i]]: {
                states[absorbing[j]]: round(abs_probs[i][j], 9) for j in range(len(absorbing))
            }
            for i in range(len(transient))
        },
    }


def _tool_simulate(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_matrix(args.get("matrix"))
    n = len(mat)
    states = _parse_states(args.get("states"), n)
    start_idx = args.get("start_index", 0)
    steps = args.get("steps", 50)
    seed = args.get("seed", 42)
    if isinstance(start_idx, bool) or not isinstance(start_idx, int) or not (0 <= start_idx < n):
        raise ValueError(f"start_index must be in [0, {n - 1}]")
    if isinstance(steps, bool) or not isinstance(steps, int) or steps < 1 or steps > 10000:
        raise ValueError("steps must be an integer between 1 and 10000")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    rng = random.Random(seed)
    path_idx = [start_idx]
    cur = start_idx
    for _ in range(steps):
        u = rng.random()
        cdf = 0.0
        nxt = n - 1
        for j, p in enumerate(mat[cur]):
            cdf += p
            if u <= cdf:
                nxt = j
                break
        path_idx.append(nxt)
        cur = nxt

    counts = Counter(path_idx)
    total = len(path_idx)
    return {
        "seed": seed,
        "steps": steps,
        "start_state": states[start_idx],
        "end_state": states[cur],
        "path": [states[i] for i in path_idx],
        "visit_counts": {states[i]: counts.get(i, 0) for i in range(n)},
        "empirical_freq": {states[i]: round(counts.get(i, 0) / total, 6) for i in range(n)},
    }


_DISPATCH = {
    "validate_chain": _tool_validate_chain,
    "stationary_distribution": _tool_stationary,
    "n_step_transition": _tool_n_step,
    "absorbing_analysis": _tool_absorbing,
    "simulate_trajectory": _tool_simulate,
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
    parser = argparse.ArgumentParser(prog="markov_chain_sim")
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
