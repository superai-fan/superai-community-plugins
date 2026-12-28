"""Deterministic seeded Monte Carlo risk simulation engine (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-monte-carlo-risk"
MAX_TRIALS = 50_000

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sample_distribution",
        "description": "Sample from normal/lognormal/triangular/pert/uniform/poisson and summarize.",
        "input_schema": {
            "type": "object",
            "properties": {
                "distribution": {
                    "type": "string",
                    "enum": ["normal", "lognormal", "triangular", "pert", "uniform", "poisson"],
                },
                "params": {"type": "object"},
                "trials": {"type": "integer", "default": 5000},
                "bins": {"type": "integer", "default": 10},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["distribution", "params"],
        },
    },
    {
        "name": "simulate_var_cvar",
        "description": "Estimate VaR, CVaR, loss probability, and percentile fan paths.",
        "input_schema": {
            "type": "object",
            "properties": {
                "initial_value": {"type": "number", "default": 100.0},
                "mu": {"type": "number", "default": 0.08},
                "sigma": {"type": "number", "default": 0.2},
                "steps": {"type": "integer", "default": 12},
                "dt": {"type": "number", "default": 1.0},
                "confidence": {"type": "number", "default": 0.95},
                "trials": {"type": "integer", "default": 5000},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "tornado_sensitivity",
        "description": "Compute one-way low/base/high swing ranking for additive or multiplicative factors.",
        "input_schema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["additive", "multiplicative"], "default": "additive"},
                "base_constant": {"type": "number", "default": 0.0},
                "factors": {"type": "array", "description": "Objects with name, low, base, high, weight (optional)."},
            },
            "required": ["factors"],
        },
    },
    {
        "name": "project_pert_schedule",
        "description": "Run Monte Carlo PERT 3-point schedule simulation with target hit rate.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "description": "Objects with name, low, mode, high."},
                "target": {"type": "number"},
                "trials": {"type": "integer", "default": 5000},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["tasks"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _num(val: Any, label: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{label} must be numeric")
    fv = float(val)
    if not math.isfinite(fv):
        raise ValueError(f"{label} must be finite")
    return fv


def _trials(raw: Any, default: int = 5000) -> int:
    val = default if raw is None else raw
    if isinstance(val, bool) or not isinstance(val, int) or val < 10 or val > MAX_TRIALS:
        raise ValueError(f"trials must be an integer between 10 and {MAX_TRIALS}")
    return val


def _seed(raw: Any, default: int = 42) -> int:
    val = default if raw is None else raw
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError("seed must be an integer")
    return val


def _percentile(sorted_vals: Sequence[float], q: float) -> float:
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = min(n - 1, lo + 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _sample_poisson(rng: random.Random, lam: float) -> int:
    if lam < 30.0:
        l_bound = math.exp(-lam)
        k = 0
        p = 1.0
        while p > l_bound:
            k += 1
            p *= rng.random()
        return k - 1
    # Normal approximation for large lambda
    return max(0, int(round(rng.gauss(lam, math.sqrt(lam)))))


def _sample_pert(rng: random.Random, low: float, mode: float, high: float, lamb: float = 4.0) -> float:
    if high < low or mode < low or mode > high:
        raise ValueError("PERT parameters must satisfy low <= mode <= high")
    span = high - low
    if span == 0.0:
        return low
    alpha = 1.0 + lamb * (mode - low) / span
    beta = 1.0 + lamb * (high - mode) / span
    return low + rng.betavariate(alpha, beta) * span


def _summarize(samples: list[float], bins: int = 10) -> dict[str, Any]:
    s = sorted(samples)
    n = len(s)
    mean = sum(s) / n
    var = sum((x - mean) ** 2 for x in s) / (n - 1) if n > 1 else 0.0
    std = math.sqrt(var)
    skew = (sum(((x - mean) / std) ** 3 for x in s) / n) if std > 1e-12 else 0.0

    lo, hi = s[0], s[-1]
    hist: list[dict[str, Any]] = []
    if bins >= 1 and hi > lo:
        width = (hi - lo) / bins
        counts = [0] * bins
        for x in s:
            idx = min(bins - 1, int((x - lo) / width))
            counts[idx] += 1
        for i in range(bins):
            hist.append(
                {
                    "bin_start": round(lo + i * width, 6),
                    "bin_end": round(lo + (i + 1) * width, 6),
                    "count": counts[i],
                }
            )

    return {
        "n": n,
        "mean": round(mean, 6),
        "std": round(std, 6),
        "skewness": round(skew, 6),
        "min": round(lo, 6),
        "max": round(hi, 6),
        "p5": round(_percentile(s, 0.05), 6),
        "p25": round(_percentile(s, 0.25), 6),
        "p50": round(_percentile(s, 0.50), 6),
        "p75": round(_percentile(s, 0.75), 6),
        "p95": round(_percentile(s, 0.95), 6),
        "histogram": hist,
    }


def _tool_sample(args: dict[str, Any]) -> dict[str, Any]:
    dist = str(args.get("distribution", "")).lower()
    params = args.get("params")
    if not isinstance(params, dict):
        raise ValueError("params must be an object")
    n = _trials(args.get("trials"), 5000)
    bins = int(args.get("bins", 10))
    seed = _seed(args.get("seed"), 42)
    rng = random.Random(seed)

    draws: list[float]
    if dist == "normal":
        mu = _num(params.get("mu", 0.0), "mu")
        sigma = _num(params.get("sigma", 1.0), "sigma")
        if sigma < 0:
            raise ValueError("sigma must be >= 0")
        draws = [rng.gauss(mu, sigma) for _ in range(n)]
    elif dist == "lognormal":
        mu = _num(params.get("mu", 0.0), "mu")
        sigma = _num(params.get("sigma", 0.5), "sigma")
        if sigma < 0:
            raise ValueError("sigma must be >= 0")
        draws = [rng.lognormvariate(mu, sigma) for _ in range(n)]
    elif dist == "triangular":
        low = _num(params["low"], "low")
        mode = _num(params["mode"], "mode")
        high = _num(params["high"], "high")
        if not (low <= mode <= high):
            raise ValueError("triangular requires low <= mode <= high")
        draws = [rng.triangular(low, high, mode) for _ in range(n)]
    elif dist == "pert":
        low = _num(params["low"], "low")
        mode = _num(params["mode"], "mode")
        high = _num(params["high"], "high")
        lamb = _num(params.get("lambda", 4.0), "lambda")
        draws = [_sample_pert(rng, low, mode, high, lamb) for _ in range(n)]
    elif dist == "uniform":
        low = _num(params["low"], "low")
        high = _num(params["high"], "high")
        if high < low:
            raise ValueError("uniform requires low <= high")
        draws = [rng.uniform(low, high) for _ in range(n)]
    elif dist == "poisson":
        lam = _num(params["lam"], "lam")
        if lam < 0:
            raise ValueError("lam must be >= 0")
        draws = [float(_sample_poisson(rng, lam)) for _ in range(n)]
    else:
        raise ValueError(f"unsupported distribution: {dist}")

    res = _summarize(draws, bins=bins)
    res["distribution"] = dist
    res["seed"] = seed
    return res


def _tool_var_cvar(args: dict[str, Any]) -> dict[str, Any]:
    v0 = _num(args.get("initial_value", 100.0), "initial_value")
    mu = _num(args.get("mu", 0.08), "mu")
    sigma = _num(args.get("sigma", 0.2), "sigma")
    steps = int(args.get("steps", 12))
    dt_step = _num(args.get("dt", 1.0 / 12.0 if steps == 12 else 1.0), "dt")
    conf = _num(args.get("confidence", 0.95), "confidence")
    n = _trials(args.get("trials"), 5000)
    seed = _seed(args.get("seed"), 42)
    if v0 <= 0 or sigma < 0 or steps < 1 or dt_step <= 0:
        raise ValueError("invalid simulation parameters")
    if not (0.5 < conf < 1.0):
        raise ValueError("confidence must be in (0.5, 1.0)")

    rng = random.Random(seed)
    drift = (mu - 0.5 * sigma * sigma) * dt_step
    vol = sigma * math.sqrt(dt_step)

    # Track full matrix of step snapshots for percentile fan
    snapshots: list[list[float]] = [[] for _ in range(steps)]
    for _ in range(n):
        val = v0
        for s in range(steps):
            z = rng.gauss(0.0, 1.0)
            val *= math.exp(drift + vol * z)
            snapshots[s].append(val)

    fan: list[dict[str, float]] = []
    for s in range(steps):
        col = sorted(snapshots[s])
        fan.append(
            {
                "step": s + 1,
                "p5": round(_percentile(col, 0.05), 4),
                "p25": round(_percentile(col, 0.25), 4),
                "p50": round(_percentile(col, 0.50), 4),
                "p75": round(_percentile(col, 0.75), 4),
                "p95": round(_percentile(col, 0.95), 4),
            }
        )

    terminal = sorted(snapshots[-1])
    losses = sorted(v0 - x for x in terminal)
    var_val = _percentile(losses, conf)
    tail_idx = max(0, int(math.floor(conf * (n - 1))))
    tail = losses[tail_idx:]
    cvar_val = sum(tail) / len(tail)
    prob_loss = sum(1 for x in terminal if x < v0) / n

    return {
        "seed": seed,
        "trials": n,
        "initial_value": round(v0, 6),
        "confidence": conf,
        "terminal_mean": round(sum(terminal) / n, 6),
        "terminal_p5": round(_percentile(terminal, 0.05), 6),
        "terminal_p50": round(_percentile(terminal, 0.50), 6),
        "terminal_p95": round(_percentile(terminal, 0.95), 6),
        "var": round(var_val, 6),
        "cvar": round(cvar_val, 6),
        "prob_loss": round(prob_loss, 6),
        "fan": fan,
    }


def _tool_tornado(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode", "additive"))
    if mode not in {"additive", "multiplicative"}:
        raise ValueError("mode must be 'additive' or 'multiplicative'")
    base_const = _num(args.get("base_constant", 1.0 if mode == "multiplicative" else 0.0), "base_constant")
    raw_factors = args.get("factors")
    if not isinstance(raw_factors, list) or not raw_factors:
        raise ValueError("factors must be a non-empty list of objects")

    factors: list[dict[str, Any]] = []
    for i, item in enumerate(raw_factors):
        if not isinstance(item, dict):
            raise ValueError(f"factors[{i}] must be an object")
        name = str(item.get("name", f"factor_{i}"))
        low = _num(item["low"], f"factors[{i}].low")
        base = _num(item["base"], f"factors[{i}].base")
        high = _num(item["high"], f"factors[{i}].high")
        weight = _num(item.get("weight", 1.0), f"factors[{i}].weight")
        factors.append({"name": name, "low": low, "base": base, "high": high, "weight": weight})

    def _eval(override_idx: int | None = None, override_val: float = 0.0) -> float:
        if mode == "additive":
            total = base_const
            for idx, f in enumerate(factors):
                val = override_val if idx == override_idx else f["base"]
                total += val * f["weight"]
            return total
        total = base_const
        for idx, f in enumerate(factors):
            val = override_val if idx == override_idx else f["base"]
            total *= val ** f["weight"]
        return total

    base_out = _eval()
    rows: list[dict[str, Any]] = []
    for idx, f in enumerate(factors):
        low_out = _eval(idx, f["low"])
        high_out = _eval(idx, f["high"])
        swing = abs(high_out - low_out)
        rows.append(
            {
                "name": f["name"],
                "low_output": round(low_out, 6),
                "high_output": round(high_out, 6),
                "delta_low": round(low_out - base_out, 6),
                "delta_high": round(high_out - base_out, 6),
                "swing": round(swing, 6),
            }
        )
    rows.sort(key=lambda r: -r["swing"])
    total_swing_sq = sum(r["swing"] ** 2 for r in rows)
    for r in rows:
        r["variance_share"] = round((r["swing"] ** 2) / total_swing_sq, 6) if total_swing_sq > 0 else 0.0
    return {
        "mode": mode,
        "base_output": round(base_out, 6),
        "ranked_factors": rows,
    }


def _tool_pert_schedule(args: dict[str, Any]) -> dict[str, Any]:
    raw_tasks = args.get("tasks")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise ValueError("tasks must be a non-empty list of {name, low, mode, high}")
    n = _trials(args.get("trials"), 5000)
    seed = _seed(args.get("seed"), 42)
    target = _num(args["target"], "target") if args.get("target") is not None else None

    tasks: list[tuple[str, float, float, float]] = []
    for i, item in enumerate(raw_tasks):
        if not isinstance(item, dict):
            raise ValueError(f"tasks[{i}] must be an object")
        name = str(item.get("name", f"task_{i}"))
        low = _num(item["low"], f"tasks[{i}].low")
        mode = _num(item["mode"], f"tasks[{i}].mode")
        high = _num(item["high"], f"tasks[{i}].high")
        if low < 0 or not (low <= mode <= high):
            raise ValueError(f"tasks[{i}] must satisfy 0 <= low <= mode <= high")
        tasks.append((name, low, mode, high))

    rng = random.Random(seed)
    totals: list[float] = []
    for _ in range(n):
        totals.append(sum(_sample_pert(rng, low, mode, high) for _, low, mode, high in tasks))
    totals.sort()

    expected_mean = sum((low + 4.0 * mode + high) / 6.0 for _, low, mode, high in tasks)
    out: dict[str, Any] = {
        "seed": seed,
        "trials": n,
        "task_count": len(tasks),
        "analytical_expected": round(expected_mean, 6),
        "simulated_mean": round(sum(totals) / n, 6),
        "p50": round(_percentile(totals, 0.50), 6),
        "p80": round(_percentile(totals, 0.80), 6),
        "p90": round(_percentile(totals, 0.90), 6),
        "p95": round(_percentile(totals, 0.95), 6),
        "min": round(totals[0], 6),
        "max": round(totals[-1], 6),
    }
    if target is not None:
        hits = sum(1 for x in totals if x <= target)
        out["target"] = round(target, 6)
        out["target_hit_probability"] = round(hits / n, 6)
    return out


_DISPATCH = {
    "sample_distribution": _tool_sample,
    "simulate_var_cvar": _tool_var_cvar,
    "tornado_sensitivity": _tool_tornado,
    "project_pert_schedule": _tool_pert_schedule,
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
    except (ValueError, TypeError, KeyError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="monte_carlo_risk")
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
