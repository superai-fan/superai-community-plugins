"""Bayesian Knowledge Tracing (BKT) skill-mastery estimator."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-bkt-mastery-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "update_mastery",
        "description": "Compute step-by-step BKT posterior mastery over a binary attempt sequence.",
        "parameters": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "description": "Binary attempt outcomes (0/1 or bool)."},
                "p_init": {"type": "number", "default": 0.2},
                "p_learn": {"type": "number", "default": 0.15},
                "p_guess": {"type": "number", "default": 0.2},
                "p_slip": {"type": "number", "default": 0.1},
                "mastery_threshold": {"type": "number", "default": 0.9},
            },
            "required": ["responses"],
        },
    },
    {
        "name": "forecast_mastery",
        "description": "Forecast attempts needed to reach mastery using seeded Monte Carlo rollouts.",
        "parameters": {
            "type": "object",
            "properties": {
                "p_known": {"type": "number", "default": 0.3},
                "p_learn": {"type": "number", "default": 0.15},
                "p_guess": {"type": "number", "default": 0.2},
                "p_slip": {"type": "number", "default": 0.1},
                "mastery_threshold": {"type": "number", "default": 0.9},
                "horizon": {"type": "integer", "default": 30},
                "simulations": {"type": "integer", "default": 400},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "fit_parameters",
        "description": "Fit BKT parameters (p_init, p_learn, p_guess, p_slip) via bounded grid-search MLE.",
        "parameters": {
            "type": "object",
            "properties": {
                "sequences": {"type": "array", "description": "List of binary response lists."},
                "grid_steps": {"type": "integer", "default": 4},
            },
            "required": ["sequences"],
        },
    },
    {
        "name": "evaluate_fit",
        "description": "Compute log-loss, Brier score, and binary accuracy on held-out sequences.",
        "parameters": {
            "type": "object",
            "properties": {
                "sequences": {"type": "array"},
                "p_init": {"type": "number", "default": 0.2},
                "p_learn": {"type": "number", "default": 0.15},
                "p_guess": {"type": "number", "default": 0.2},
                "p_slip": {"type": "number", "default": 0.1},
            },
            "required": ["sequences"],
        },
    },
    {
        "name": "batch_skill_dashboard",
        "description": "Evaluate mastery across multiple skills and prioritize weakest concepts.",
        "parameters": {
            "type": "object",
            "properties": {
                "skills": {"type": "array", "description": "List of {id, responses, p_init?, p_learn?, p_guess?, p_slip?}."},
                "mastery_threshold": {"type": "number", "default": 0.9},
            },
            "required": ["skills"],
        },
    },
]


def _validate_params(p_init: float, p_learn: float, p_guess: float, p_slip: float) -> None:
    for name, val in (("p_init", p_init), ("p_learn", p_learn), ("p_guess", p_guess), ("p_slip", p_slip)):
        if not (0.0 <= val <= 1.0):
            raise ValueError(f"{name} must be in [0, 1]")
    if p_guess + p_slip >= 1.0:
        raise ValueError("identifiability requires p_guess + p_slip < 1.0")


def _normalize_responses(raw: Any) -> list[int]:
    if not isinstance(raw, list):
        raise ValueError("responses must be a list of 0/1 outcomes")
    out: list[int] = []
    for item in raw:
        if isinstance(item, bool):
            out.append(1 if item else 0)
        elif isinstance(item, int) and item in (0, 1):
            out.append(item)
        else:
            raise ValueError(f"invalid response outcome: {item}")
    return out


def _bkt_step(p_known: float, obs: int, p_learn: float, p_guess: float, p_slip: float) -> tuple[float, float]:
    """Perform one BKT predict + Bayes update + transition step."""
    p_correct = p_known * (1.0 - p_slip) + (1.0 - p_known) * p_guess
    if obs == 1:
        denom = max(1e-12, p_correct)
        p_post = (p_known * (1.0 - p_slip)) / denom
    else:
        denom = max(1e-12, 1.0 - p_correct)
        p_post = (p_known * p_slip) / denom
    p_next = p_post + (1.0 - p_post) * p_learn
    return p_correct, max(0.0, min(1.0, p_next))


def _eval_sequences(
    sequences: list[list[int]],
    p_init: float,
    p_learn: float,
    p_guess: float,
    p_slip: float,
) -> dict[str, Any]:
    total = 0
    nll = 0.0
    brier = 0.0
    correct_preds = 0
    for seq in sequences:
        p_k = p_init
        for obs in seq:
            p_c, p_k = _bkt_step(p_k, obs, p_learn, p_guess, p_slip)
            p_c_clip = max(1e-9, min(1.0 - 1e-9, p_c))
            nll -= obs * math.log(p_c_clip) + (1 - obs) * math.log(1.0 - p_c_clip)
            brier += (p_c - obs) ** 2
            pred = 1 if p_c >= 0.5 else 0
            if pred == obs:
                correct_preds += 1
            total += 1
    if total == 0:
        raise ValueError("sequences contain zero observations")
    return {
        "observations": total,
        "negative_log_likelihood": round(nll, 4),
        "log_loss": round(nll / float(total), 4),
        "brier_score": round(brier / float(total), 4),
        "accuracy": round(correct_preds / float(total), 4),
    }


def _tool_update_mastery(args: dict[str, Any]) -> dict[str, Any]:
    responses = _normalize_responses(args.get("responses"))
    p_init = float(args.get("p_init", 0.2))
    p_learn = float(args.get("p_learn", 0.15))
    p_guess = float(args.get("p_guess", 0.2))
    p_slip = float(args.get("p_slip", 0.1))
    threshold = float(args.get("mastery_threshold", 0.9))
    _validate_params(p_init, p_learn, p_guess, p_slip)

    p_k = p_init
    trace: list[dict[str, Any]] = []
    first_mastery_step: int | None = None
    for idx, obs in enumerate(responses, 1):
        p_c, p_k = _bkt_step(p_k, obs, p_learn, p_guess, p_slip)
        if first_mastery_step is None and p_k >= threshold:
            first_mastery_step = idx
        trace.append({
            "step": idx,
            "response": obs,
            "pred_correct": round(p_c, 4),
            "p_mastery_after": round(p_k, 4),
        })
    next_correct = p_k * (1.0 - p_slip) + (1.0 - p_k) * p_guess
    return {
        "params": {"p_init": p_init, "p_learn": p_learn, "p_guess": p_guess, "p_slip": p_slip},
        "attempts": len(responses),
        "final_mastery": round(p_k, 4),
        "next_correct_prob": round(next_correct, 4),
        "mastery_threshold": threshold,
        "is_mastered": p_k >= threshold,
        "first_mastery_step": first_mastery_step,
        "trace": trace,
    }


def _tool_forecast_mastery(args: dict[str, Any]) -> dict[str, Any]:
    p_known = float(args.get("p_known", 0.3))
    p_learn = float(args.get("p_learn", 0.15))
    p_guess = float(args.get("p_guess", 0.2))
    p_slip = float(args.get("p_slip", 0.1))
    threshold = float(args.get("mastery_threshold", 0.9))
    horizon = max(1, int(args.get("horizon", 30)))
    sims = max(50, min(2000, int(args.get("simulations", 400))))
    seed = int(args.get("seed", 42))
    _validate_params(p_known, p_learn, p_guess, p_slip)

    if p_known >= threshold:
        return {
            "already_mastered": True,
            "reach_probability": 1.0,
            "median_attempts": 0,
            "p90_attempts": 0,
            "mean_attempts": 0.0,
        }

    rng = random.Random(seed)
    hits: list[int] = []
    for _ in range(sims):
        est = p_known
        true_state = 1 if rng.random() < p_known else 0
        for step in range(1, horizon + 1):
            prob_c = (1.0 - p_slip) if true_state == 1 else p_guess
            obs = 1 if rng.random() < prob_c else 0
            _, est = _bkt_step(est, obs, p_learn, p_guess, p_slip)
            if true_state == 0 and rng.random() < p_learn:
                true_state = 1
            if est >= threshold:
                hits.append(step)
                break

    hits.sort()
    reach_prob = round(len(hits) / float(sims), 4)
    median = hits[len(hits) // 2] if hits else None
    p90 = hits[min(len(hits) - 1, int(len(hits) * 0.9))] if hits else None
    mean_att = round(sum(hits) / float(len(hits)), 2) if hits else None
    return {
        "already_mastered": False,
        "horizon": horizon,
        "simulations": sims,
        "reach_probability": reach_prob,
        "median_attempts": median,
        "p90_attempts": p90,
        "mean_attempts": mean_att,
    }


def _tool_fit_parameters(args: dict[str, Any]) -> dict[str, Any]:
    raw_seqs = args.get("sequences")
    if not isinstance(raw_seqs, list) or not raw_seqs:
        raise ValueError("sequences must be a non-empty list of binary lists")
    sequences = [_normalize_responses(s) for s in raw_seqs]
    steps = max(2, min(6, int(args.get("grid_steps", 4))))

    init_vals = [0.1 + 0.6 * i / max(1, steps - 1) for i in range(steps)]
    learn_vals = [0.05 + 0.35 * i / max(1, steps - 1) for i in range(steps)]
    guess_vals = [0.05 + 0.25 * i / max(1, steps - 1) for i in range(steps)]
    slip_vals = [0.02 + 0.2 * i / max(1, steps - 1) for i in range(steps)]

    best_nll = math.inf
    best_params = (0.2, 0.15, 0.2, 0.1)
    for pi in init_vals:
        for pl in learn_vals:
            for pg in guess_vals:
                for ps in slip_vals:
                    if pg + ps >= 0.95:
                        continue
                    metrics = _eval_sequences(sequences, pi, pl, pg, ps)
                    if metrics["negative_log_likelihood"] < best_nll:
                        best_nll = metrics["negative_log_likelihood"]
                        best_params = (round(pi, 4), round(pl, 4), round(pg, 4), round(ps, 4))

    fitted = _eval_sequences(sequences, *best_params)
    return {
        "sequence_count": len(sequences),
        "best_params": {
            "p_init": best_params[0],
            "p_learn": best_params[1],
            "p_guess": best_params[2],
            "p_slip": best_params[3],
        },
        "fit_metrics": fitted,
    }


def _tool_evaluate_fit(args: dict[str, Any]) -> dict[str, Any]:
    raw_seqs = args.get("sequences")
    if not isinstance(raw_seqs, list) or not raw_seqs:
        raise ValueError("sequences must be a non-empty list of binary lists")
    sequences = [_normalize_responses(s) for s in raw_seqs]
    p_init = float(args.get("p_init", 0.2))
    p_learn = float(args.get("p_learn", 0.15))
    p_guess = float(args.get("p_guess", 0.2))
    p_slip = float(args.get("p_slip", 0.1))
    _validate_params(p_init, p_learn, p_guess, p_slip)
    return _eval_sequences(sequences, p_init, p_learn, p_guess, p_slip)


def _tool_batch_skill_dashboard(args: dict[str, Any]) -> dict[str, Any]:
    skills_raw = args.get("skills")
    if not isinstance(skills_raw, list) or not skills_raw:
        raise ValueError("skills must be a non-empty list")
    threshold = float(args.get("mastery_threshold", 0.9))
    rows = []
    for idx, sk in enumerate(skills_raw):
        if not isinstance(sk, dict):
            raise ValueError(f"skills[{idx}] must be an object")
        sid = str(sk.get("id", f"skill_{idx}"))
        res = _tool_update_mastery({
            "responses": sk.get("responses", []),
            "p_init": sk.get("p_init", 0.2),
            "p_learn": sk.get("p_learn", 0.15),
            "p_guess": sk.get("p_guess", 0.2),
            "p_slip": sk.get("p_slip", 0.1),
            "mastery_threshold": threshold,
        })
        rows.append({
            "skill_id": sid,
            "attempts": res["attempts"],
            "mastery": res["final_mastery"],
            "is_mastered": res["is_mastered"],
            "gap_to_threshold": round(max(0.0, threshold - res["final_mastery"]), 4),
        })
    rows.sort(key=lambda r: (r["mastery"], r["skill_id"]))
    mastered_cnt = sum(1 for r in rows if r["is_mastered"])
    return {
        "skill_count": len(rows),
        "mastered_count": mastered_cnt,
        "mastery_rate": round(mastered_cnt / float(len(rows)), 4),
        "avg_mastery": round(sum(r["mastery"] for r in rows) / float(len(rows)), 4),
        "priority_order": [r["skill_id"] for r in rows if not r["is_mastered"]],
        "skills": rows,
    }


_HANDLERS = {
    "update_mastery": _tool_update_mastery,
    "forecast_mastery": _tool_forecast_mastery,
    "fit_parameters": _tool_fit_parameters,
    "evaluate_fit": _tool_evaluate_fit,
    "batch_skill_dashboard": _tool_batch_skill_dashboard,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="BKT Skill Mastery Estimator CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
