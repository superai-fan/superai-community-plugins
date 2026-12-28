"""Pure-stdlib pairwise blind-comparison Elo and Bradley-Terry leaderboard calculator."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-model-eval-elo"

_Z_TABLE: dict[float, float] = {
    0.80: 0.8416,
    0.85: 1.0364,
    0.90: 1.2816,
    0.95: 1.6449,
    0.975: 1.9600,
    0.99: 2.3263,
    0.995: 2.5758,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_leaderboard",
        "description": "Compute Elo or Bradley-Terry ratings, W/L/D counts, and bootstrap CIs from pairwise matches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matches": {"type": "array", "items": {"type": "object"}},
                "method": {"type": "string", "enum": ["elo", "bradley_terry"]},
                "initial_rating": {"type": "number"},
                "k_factor": {"type": "number"},
                "bootstrap_samples": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["matches"],
        },
    },
    {
        "name": "head_to_head_matrix",
        "description": "Build pairwise win/loss/draw matrix and win rates from match records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matches": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["matches"],
        },
    },
    {
        "name": "predict_win_probability",
        "description": "Predict expected win probability for model A over model B from Elo ratings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rating_a": {"type": "number"},
                "rating_b": {"type": "number"},
            },
            "required": ["rating_a", "rating_b"],
        },
    },
    {
        "name": "estimate_sample_size",
        "description": "Estimate minimum blind pairwise battles needed to separate a given Elo gap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "elo_delta": {"type": "number"},
                "alpha": {"type": "number"},
                "power": {"type": "number"},
            },
            "required": ["elo_delta"],
        },
    },
]


def _normalize_matches(matches: list[dict[str, Any]]) -> list[tuple[str, str, float]]:
    """Return list of (model_a, model_b, score_a) where score_a is 1.0, 0.5, or 0.0."""
    if not isinstance(matches, list) or not matches:
        raise ValueError("matches must be a non-empty list of objects")
    norm: list[tuple[str, str, float]] = []
    for idx, m in enumerate(matches):
        if not isinstance(m, dict):
            raise ValueError(f"match[{idx}] must be an object")
        ma = str(m.get("a", m.get("model_a", ""))).strip()
        mb = str(m.get("b", m.get("model_b", ""))).strip()
        if not ma or not mb or ma == mb:
            raise ValueError(f"match[{idx}] must specify two distinct models")
        winner = str(m.get("winner", "")).strip().lower()
        if winner in ("a", "model_a", ma.lower()):
            sa = 1.0
        elif winner in ("b", "model_b", mb.lower()):
            sa = 0.0
        elif winner in ("tie", "draw", "both_bad", "both_good"):
            sa = 0.5
        else:
            raise ValueError(f"match[{idx}] has unrecognized winner '{m.get('winner')}'")
        norm.append((ma, mb, sa))
    return norm


def _expected_score(ra: float, rb: float) -> float:
    return 1.0 / (1.0 + 10.0 ** ((rb - ra) / 400.0))


def _fit_elo(norm: list[tuple[str, str, float]], initial: float = 1200.0, k_factor: float = 24.0) -> dict[str, float]:
    ratings: dict[str, float] = {}
    for ma, mb, sa in norm:
        ra = ratings.setdefault(ma, initial)
        rb = ratings.setdefault(mb, initial)
        ea = _expected_score(ra, rb)
        eb = 1.0 - ea
        ratings[ma] = ra + k_factor * (sa - ea)
        ratings[mb] = rb + k_factor * ((1.0 - sa) - eb)
    return ratings


def _fit_bradley_terry(norm: list[tuple[str, str, float]], initial: float = 1200.0, iterations: int = 80) -> dict[str, float]:
    models = sorted({m for a, b, _ in norm for m in (a, b)})
    # Add tiny Laplace prior to keep strengths finite when a model is undefeated.
    wins: dict[str, float] = {m: 0.0 for m in models}
    pair_counts: dict[tuple[str, str], float] = {}
    for ma, mb, sa in norm:
        wins[ma] += sa
        wins[mb] += (1.0 - sa)
        key = (ma, mb) if ma < mb else (mb, ma)
        pair_counts[key] = pair_counts.get(key, 0.0) + 1.0

    strength: dict[str, float] = {m: 1.0 for m in models}
    eps = 0.05
    for _ in range(iterations):
        next_s: dict[str, float] = {}
        for m in models:
            denom = 0.0
            for other in models:
                if other == m:
                    continue
                key = (m, other) if m < other else (other, m)
                nij = pair_counts.get(key, 0.0)
                if nij > 0:
                    denom += nij / (strength[m] + strength[other])
            # Regularize lightly against zero-win collapse.
            denom += eps / (strength[m] + 1.0)
            num = wins[m] + 0.5 * eps
            next_s[m] = num / denom if denom > 0 else 1.0
        geo_mean = math.exp(sum(math.log(max(1e-12, v)) for v in next_s.values()) / len(models))
        strength = {m: v / geo_mean for m, v in next_s.items()}

    scale = 400.0 / math.log(10.0)
    return {m: initial + scale * math.log(max(1e-12, strength[m])) for m in models}


def head_to_head_matrix(matches: list[dict[str, Any]]) -> dict[str, Any]:
    """Build pairwise win/loss/draw matrix from battle records."""
    norm = _normalize_matches(matches)
    models = sorted({m for a, b, _ in norm for m in (a, b)})
    matrix: dict[str, dict[str, dict[str, Any]]] = {
        m: {o: {"wins": 0, "losses": 0, "draws": 0, "total": 0, "win_rate": 0.0} for o in models if o != m}
        for m in models
    }
    for ma, mb, sa in norm:
        if math.isclose(sa, 1.0):
            matrix[ma][mb]["wins"] += 1
            matrix[mb][ma]["losses"] += 1
        elif math.isclose(sa, 0.0):
            matrix[ma][mb]["losses"] += 1
            matrix[mb][ma]["wins"] += 1
        else:
            matrix[ma][mb]["draws"] += 1
            matrix[mb][ma]["draws"] += 1
        matrix[ma][mb]["total"] += 1
        matrix[mb][ma]["total"] += 1

    for m in models:
        for o, cell in matrix[m].items():
            if cell["total"] > 0:
                cell["win_rate"] = round((cell["wins"] + 0.5 * cell["draws"]) / cell["total"], 4)

    return {"model_count": len(models), "match_count": len(norm), "models": models, "matrix": matrix}


def compute_leaderboard(
    matches: list[dict[str, Any]],
    method: str = "bradley_terry",
    initial_rating: float = 1200.0,
    k_factor: float = 24.0,
    bootstrap_samples: int = 100,
    seed: int = 42,
) -> dict[str, Any]:
    """Fit ratings with seeded bootstrap CIs and W/L/D statistics."""
    if method not in ("elo", "bradley_terry"):
        raise ValueError("method must be 'elo' or 'bradley_terry'")
    if bootstrap_samples < 0:
        raise ValueError("bootstrap_samples must be >= 0")
    norm = _normalize_matches(matches)
    fit_fn = (lambda data: _fit_bradley_terry(data, initial=initial_rating)) if method == "bradley_terry" else (lambda data: _fit_elo(data, initial=initial_rating, k_factor=k_factor))
    point = fit_fn(norm)

    records: dict[str, dict[str, int]] = {m: {"wins": 0, "losses": 0, "draws": 0, "games": 0} for m in point}
    for ma, mb, sa in norm:
        records[ma]["games"] += 1
        records[mb]["games"] += 1
        if math.isclose(sa, 1.0):
            records[ma]["wins"] += 1
            records[mb]["losses"] += 1
        elif math.isclose(sa, 0.0):
            records[ma]["losses"] += 1
            records[mb]["wins"] += 1
        else:
            records[ma]["draws"] += 1
            records[mb]["draws"] += 1

    boot_map: dict[str, list[float]] = {m: [] for m in point}
    if bootstrap_samples > 0:
        rng = random.Random(seed)
        n = len(norm)
        for _ in range(bootstrap_samples):
            resample = [norm[rng.randrange(n)] for _ in range(n)]
            r_fit = fit_fn(resample)
            for m, val in r_fit.items():
                boot_map[m].append(val)

    rows: list[dict[str, Any]] = []
    for m, rating in point.items():
        rec = records[m]
        samples = sorted(boot_map[m])
        if samples:
            lo = samples[max(0, int(math.floor(0.025 * len(samples))))]
            hi = samples[min(len(samples) - 1, int(math.ceil(0.975 * len(samples))) - 1)]
            ci = [round(lo, 1), round(hi, 1)]
        else:
            ci = [round(rating, 1), round(rating, 1)]
        wr = (rec["wins"] + 0.5 * rec["draws"]) / rec["games"] if rec["games"] else 0.0
        rows.append({
            "model": m,
            "rating": round(rating, 1),
            "ci_95": ci,
            "games": rec["games"],
            "wins": rec["wins"],
            "losses": rec["losses"],
            "draws": rec["draws"],
            "win_rate": round(wr, 4),
        })

    rows.sort(key=lambda item: (-item["rating"], -item["win_rate"], item["model"]))
    for rank, row in enumerate(rows, start=1):
        row["rank"] = rank
    mean_r = statistics.mean(point.values()) if point else initial_rating
    return {
        "method": method,
        "match_count": len(norm),
        "model_count": len(rows),
        "mean_rating": round(mean_r, 1),
        "bootstrap_samples": bootstrap_samples,
        "leaderboard": rows,
    }


def predict_win_probability(rating_a: float, rating_b: float) -> dict[str, Any]:
    """Predict expected win probability for model A vs model B."""
    pa = _expected_score(float(rating_a), float(rating_b))
    return {
        "rating_a": float(rating_a),
        "rating_b": float(rating_b),
        "elo_diff": round(float(rating_a) - float(rating_b), 2),
        "win_prob_a": round(pa, 4),
        "win_prob_b": round(1.0 - pa, 4),
    }


def estimate_sample_size(elo_delta: float, alpha: float = 0.05, power: float = 0.80) -> dict[str, Any]:
    """Estimate minimum pairwise battles needed to detect an Elo gap vs 50/50 null."""
    delta = abs(float(elo_delta))
    if delta <= 0:
        raise ValueError("elo_delta must be non-zero")
    if not (0.001 <= alpha <= 0.2):
        raise ValueError("alpha must be in [0.001, 0.2]")
    if not (0.5 < power < 0.999):
        raise ValueError("power must be in (0.5, 0.999)")

    p1 = _expected_score(delta, 0.0)
    effect = abs(p1 - 0.5)
    z_alpha = _Z_TABLE.get(round(1.0 - alpha / 2.0, 3), 1.96)
    z_beta = _Z_TABLE.get(round(power, 2), 0.8416)
    # Normal approximation for one-sample proportion test against p0=0.5.
    num = (z_alpha * 0.5 + z_beta * math.sqrt(p1 * (1.0 - p1))) ** 2
    n_req = math.ceil(num / (effect ** 2))
    return {
        "elo_delta": delta,
        "implied_win_rate": round(p1, 4),
        "alpha": alpha,
        "power": power,
        "min_battles": n_req,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_leaderboard":
            result = compute_leaderboard(
                matches=args["matches"],
                method=str(args.get("method", "bradley_terry")),
                initial_rating=float(args.get("initial_rating", 1200.0)),
                k_factor=float(args.get("k_factor", 24.0)),
                bootstrap_samples=int(args.get("bootstrap_samples", 100)),
                seed=int(args.get("seed", 42)),
            )
        elif tool_name == "head_to_head_matrix":
            result = head_to_head_matrix(args["matches"])
        elif tool_name == "predict_win_probability":
            result = predict_win_probability(args["rating_a"], args["rating_b"])
        elif tool_name == "estimate_sample_size":
            result = estimate_sample_size(
                elo_delta=float(args["elo_delta"]),
                alpha=float(args.get("alpha", 0.05)),
                power=float(args.get("power", 0.80)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Pairwise blind-comparison Elo leaderboard engine")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
