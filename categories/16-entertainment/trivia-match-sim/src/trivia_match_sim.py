"""Pure Python 3.12 stdlib quiz difficulty curve, survival, and Monte Carlo simulator."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from typing import Any

PLUGIN_ID = "superai-trivia-match-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "model_survival_curve",
        "description": "Compute exact round-by-round survival probabilities, eliminations, and expected payout with safe havens.",
        "inputSchema": {
            "type": "object",
            "required": ["pass_probs"],
            "properties": {
                "pass_probs": {"type": "array", "items": {"type": "number"}},
                "round_rewards": {"type": "array", "items": {"type": "number"}},
                "safe_havens": {"type": "array", "items": {"type": "integer"}, "default": []},
            },
        },
    },
    {
        "name": "simulate_tournament",
        "description": "Run a seeded Monte Carlo simulation of trivia contestants with lives, streaks, and lifelines.",
        "inputSchema": {
            "type": "object",
            "required": ["pass_probs"],
            "properties": {
                "pass_probs": {"type": "array", "items": {"type": "number"}},
                "players": {"type": "integer", "minimum": 50, "maximum": 5000, "default": 1000},
                "lives": {"type": "integer", "minimum": 1, "maximum": 5, "default": 1},
                "streak_bonus": {"type": "number", "minimum": 0, "maximum": 100, "default": 25},
                "base_points": {"type": "number", "minimum": 1, "maximum": 1000, "default": 100},
                "fifty_fifty_count": {"type": "integer", "minimum": 0, "maximum": 5, "default": 0},
                "skip_count": {"type": "integer", "minimum": 0, "maximum": 5, "default": 0},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "tune_difficulty_curve",
        "description": "Solve for a smooth monotonic per-round pass-probability ladder targeting a desired final clear rate.",
        "inputSchema": {
            "type": "object",
            "required": ["rounds", "target_clear_rate"],
            "properties": {
                "rounds": {"type": "integer", "minimum": 2, "maximum": 20},
                "target_clear_rate": {"type": "number", "minimum": 0.01, "maximum": 0.95},
                "opening_prob": {"type": "number", "minimum": 0.5, "maximum": 0.99, "default": 0.95},
                "shape": {"type": "string", "enum": ["linear", "exponential", "s_curve"], "default": "linear"},
            },
        },
    },
    {
        "name": "compare_lifeline_impact",
        "description": "Compare survival rate and expected score lift of 50/50, skip, extra life, and combined lifelines.",
        "inputSchema": {
            "type": "object",
            "required": ["pass_probs"],
            "properties": {
                "pass_probs": {"type": "array", "items": {"type": "number"}},
                "players": {"type": "integer", "minimum": 100, "maximum": 3000, "default": 1000},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
]


def _validate_probs(pass_probs: list[float]) -> list[float]:
    if not isinstance(pass_probs, list) or not pass_probs:
        raise ValueError("pass_probs must be a non-empty list of probabilities.")
    cleaned: list[float] = []
    for idx, p in enumerate(pass_probs):
        val = float(p)
        if not (0.0 < val <= 1.0):
            raise ValueError(f"Round {idx + 1} probability {p!r} must be in (0, 1].")
        cleaned.append(val)
    return cleaned


def _boosted_prob_5050(p: float) -> float:
    # Eliminating two wrong options shifts remaining error probability roughly halfway
    return min(0.99, 1.0 - (1.0 - p) * 0.45)


def model_survival_curve(
    pass_probs: list[float],
    round_rewards: list[float] | None = None,
    safe_havens: list[int] | None = None,
) -> dict[str, Any]:
    """Compute exact survival curve, elimination shares, and expected safe-haven reward."""
    probs = _validate_probs(pass_probs)
    n = len(probs)
    rewards = (
        [float(r) for r in round_rewards]
        if round_rewards is not None
        else [100.0 * (2 ** i) for i in range(n)]
    )
    if len(rewards) != n:
        raise ValueError("round_rewards length must match pass_probs length.")
    havens = {int(h) for h in (safe_havens or []) if 1 <= int(h) <= n}

    surv = 1.0
    last_safe = 0.0
    expected_reward = 0.0
    expected_rounds = 0.0
    rows: list[dict[str, Any]] = []
    warnings: list[str] = []

    for i, p in enumerate(probs, start=1):
        elim_here = surv * (1.0 - p)
        expected_reward += elim_here * last_safe
        surv_after = surv * p
        expected_rounds += surv_after
        if i in havens:
            last_safe = rewards[i - 1]
        if i > 1 and p - probs[i - 2] > 0.15:
            warnings.append(f"Round {i} becomes noticeably easier (+{round(p - probs[i - 2], 3)}) than Round {i - 1}.")
        if i > 1 and probs[i - 2] - p > 0.30:
            warnings.append(f"Steep cliff at Round {i} (-{round(probs[i - 2] - p, 3)}).")
        rows.append({
            "round": i,
            "pass_prob": round(p, 4),
            "survival_entering": round(surv, 4),
            "elimination_share": round(elim_here, 4),
            "survival_after": round(surv_after, 4),
            "reward": rewards[i - 1],
            "is_safe_haven": i in havens,
        })
        surv = surv_after

    expected_reward += surv * rewards[-1]
    return {
        "rounds": n,
        "final_clear_rate": round(surv, 4),
        "expected_rounds_cleared": round(expected_rounds, 3),
        "expected_reward": round(expected_reward, 2),
        "median_exit_round": next((r["round"] for r in rows if r["survival_after"] <= 0.5), n),
        "warnings": warnings,
        "curve": rows,
    }


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * pct
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def simulate_tournament(
    pass_probs: list[float],
    players: int = 1000,
    lives: int = 1,
    streak_bonus: float = 25.0,
    base_points: float = 100.0,
    fifty_fifty_count: int = 0,
    skip_count: int = 0,
    seed: int = 42,
) -> dict[str, Any]:
    """Run seeded Monte Carlo trivia simulation with lives, streaks, and lifelines."""
    probs = _validate_probs(pass_probs)
    if not (50 <= players <= 5000):
        raise ValueError("players must be between 50 and 5000.")
    if not (1 <= lives <= 5):
        raise ValueError("lives must be between 1 and 5.")
    if not (0 <= fifty_fifty_count <= 5 and 0 <= skip_count <= 5):
        raise ValueError("lifeline counts must be between 0 and 5.")

    rng = random.Random(seed)
    n = len(probs)
    scores: list[float] = []
    cleared_list: list[int] = []
    elim_counts = [0] * (n + 1)  # index 1..n = eliminated in round, 0 = cleared all

    for _ in range(players):
        rem_lives = lives
        rem_50 = fifty_fifty_count
        rem_skip = skip_count
        streak = 0
        score = 0.0
        cleared = 0
        eliminated_at = 0

        for idx, p in enumerate(probs, start=1):
            use_p = p
            # Smart players spend skip on hardest remaining risky rounds, 50/50 on mid-hard rounds
            if rem_skip > 0 and p < 0.65:
                rem_skip -= 1
                cleared += 1
                score += base_points
                continue
            if rem_50 > 0 and p < 0.80:
                rem_50 -= 1
                use_p = _boosted_prob_5050(p)
            if rng.random() <= use_p:
                streak += 1
                cleared += 1
                score += base_points + (streak - 1) * streak_bonus
            else:
                streak = 0
                rem_lives -= 1
                if rem_lives <= 0:
                    eliminated_at = idx
                    break
        scores.append(score)
        cleared_list.append(cleared)
        elim_counts[eliminated_at] += 1

    scores.sort()
    winners = elim_counts[0]
    return {
        "seed": seed,
        "players": players,
        "rounds": n,
        "lives": lives,
        "fifty_fifty_count": fifty_fifty_count,
        "skip_count": skip_count,
        "clear_rate": round(winners / players, 4),
        "winners": winners,
        "avg_rounds_cleared": round(statistics.mean(cleared_list), 3),
        "avg_score": round(statistics.mean(scores), 2),
        "score_percentiles": {
            "p10": round(_percentile(scores, 0.10), 2),
            "p25": round(_percentile(scores, 0.25), 2),
            "p50": round(_percentile(scores, 0.50), 2),
            "p75": round(_percentile(scores, 0.75), 2),
            "p90": round(_percentile(scores, 0.90), 2),
        },
        "eliminations_by_round": {str(i): elim_counts[i] for i in range(1, n + 1)},
    }


def _build_shape_probs(rounds: int, opening: float, closing: float, shape: str) -> list[float]:
    probs: list[float] = []
    for i in range(rounds):
        t = i / max(rounds - 1, 1)
        if shape == "linear":
            w = t
        elif shape == "exponential":
            w = t ** 1.8
        else:
            # Smoothstep S-curve
            w = 3 * t * t - 2 * t * t * t
        val = opening + (closing - opening) * w
        probs.append(max(0.05, min(0.99, val)))
    return probs


def tune_difficulty_curve(
    rounds: int,
    target_clear_rate: float,
    opening_prob: float = 0.95,
    shape: str = "linear",
) -> dict[str, Any]:
    """Binary-search closing pass probability to hit a target final completion rate."""
    if not (2 <= rounds <= 20):
        raise ValueError("rounds must be between 2 and 20.")
    if not (0.01 <= target_clear_rate <= 0.95):
        raise ValueError("target_clear_rate must be between 0.01 and 0.95.")
    if not (0.5 <= opening_prob <= 0.99):
        raise ValueError("opening_prob must be between 0.5 and 0.99.")
    if shape not in {"linear", "exponential", "s_curve"}:
        raise ValueError("shape must be 'linear', 'exponential', or 's_curve'.")

    lo, hi = 0.05, opening_prob
    best_probs = _build_shape_probs(rounds, opening_prob, lo, shape)
    for _ in range(40):
        mid = (lo + hi) / 2.0
        cand = _build_shape_probs(rounds, opening_prob, mid, shape)
        rate = math.prod(cand)
        best_probs = cand
        if rate < target_clear_rate:
            lo = mid
        else:
            hi = mid

    achieved = math.prod(best_probs)
    rounded_probs = [round(p, 4) for p in best_probs]
    return {
        "rounds": rounds,
        "shape": shape,
        "opening_prob": opening_prob,
        "closing_prob": rounded_probs[-1],
        "target_clear_rate": target_clear_rate,
        "achieved_clear_rate": round(achieved, 4),
        "error": round(abs(achieved - target_clear_rate), 5),
        "pass_probs": rounded_probs,
    }


def compare_lifeline_impact(
    pass_probs: list[float],
    players: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare clear rate and expected score lift across standard lifeline packages."""
    base = simulate_tournament(pass_probs, players=players, lives=1, seed=seed)
    scenarios = [
        ("baseline", 1, 0, 0),
        ("one_fifty_fifty", 1, 1, 0),
        ("one_skip", 1, 0, 1),
        ("one_extra_life", 2, 0, 0),
        ("combo_50_and_skip", 1, 1, 1),
    ]
    rows = []
    for label, lives, f50, skp in scenarios:
        res = base if label == "baseline" else simulate_tournament(
            pass_probs, players=players, lives=lives, fifty_fifty_count=f50, skip_count=skp, seed=seed
        )
        rows.append({
            "scenario": label,
            "clear_rate": res["clear_rate"],
            "clear_rate_delta": round(res["clear_rate"] - base["clear_rate"], 4),
            "avg_score": res["avg_score"],
            "avg_score_delta": round(res["avg_score"] - base["avg_score"], 2),
            "avg_rounds_cleared": res["avg_rounds_cleared"],
        })
    return {
        "rounds": len(pass_probs),
        "players": players,
        "seed": seed,
        "scenarios": rows,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "model_survival_curve":
        return model_survival_curve(**args)
    if name == "simulate_tournament":
        return simulate_tournament(**args)
    if name == "tune_difficulty_curve":
        return tune_difficulty_curve(**args)
    if name == "compare_lifeline_impact":
        return compare_lifeline_impact(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bracket & Quiz Difficulty Curve Modeler CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args()
    if parsed.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
